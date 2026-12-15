import { createGunzip } from 'node:zlib';
import { StringDecoder } from 'node:string_decoder';
import { defineAdapter, plain, ts, type AdapterContext } from '../../../../server/src/core/adapter.ts';
import { inBounds, type CityEvent, type EventKind } from '../../../../shared/model.ts';
import { shared } from '../_gedeeld.ts';

/**
 * Wat er op de weg gebeurt, uit de open data van het NDW (opendata.ndw.nu, DATEX II, zonder sleutel):
 * 1. ndw-verkeer: ongevallen, pech, voorwerpen op de weg, files en afsluitingen die nu gelden (actueel_beeld,
 *    veiligheidsgerelateerde_informatie_srti en tijdelijke_verkeersmaatregelen_afsluitingen), elke 2 minuten.
 * 2. ndw-brugopeningen: de geplande opening van beweegbare bruggen voor de scheepvaart, de komende twee uur.
 * 3. ndw-werkzaamheden: de landelijke planning van wegwerkzaamheden en evenementen (wegbeheerders en gemeenten via
 *    Melvin), elk uur. Het bestand is uitgepakt zo'n 160 MB, dus het wordt in stukken gelezen, per situatie.
 * Een situatie kan uit meer records bestaan (een afsluiting met een omleiding en een lagere snelheid); per situatie
 * komt er één gebeurtenis op de kaart, van het record dat het meest zegt. De lijn van de weg gaat mee als `path`.
 * De bestanden zijn landelijk: draaien er meer steden op één machine, dan delen ze één download (_gedeeld.ts).
 */
const NDW = 'https://opendata.ndw.nu/', MIN = 60e3, HOUR = 60 * MIN, DAY = 24 * HOUR;
const URL_INFO = 'https://www.ndw.nu/', BRUG_INFO = 'https://www.ndw.nu/', WERK_INFO = 'https://www.melvin.ndw.nu/';

export interface Rec {
  id: string; situation: string; type: string; lat: number; lon: number; path?: [number, number][];
  start?: number; end?: number; periods: [number, number][]; bron?: string; cause?: string; sub?: string; road?: string;
  comments: string[]; lanes?: [number, number]; limit?: number;
}

const unxml = (s: string) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, '&');
const val = (x: string, tag: string) => { const m = x.match(new RegExp(`<${tag}>([^<]*)</${tag}>`)); return m ? unxml(m[1]).trim() : undefined; };
const SUB = ['sit:roadOrCarriagewayOrLaneManagementType', 'sit:roadMaintenanceType', 'sit:constructionWorkType', 'sit:vehicleObstructionType', 'sit:obstructionType',
  'sit:abnormalTrafficType', 'sit:accidentType', 'sit:publicEventType', 'sit:generalNetworkManagementType', 'sit:reroutingManagementType', 'sit:speedManagementType'];

/** The records of one <sit:situation>, each with a place in the frame (records elsewhere are left out). */
export function records(situation: string): Rec[] {
  const sid = situation.match(/<sit:situation id="([^"]+)"/)?.[1] ?? '', out: Rec[] = [];
  for (const m of situation.matchAll(/<sit:situationRecord xsi:type="sit:(\w+)" id="([^"]+)"[^>]*>([\s\S]*?)<\/sit:situationRecord>/g)) {
    const [, type, id, r] = m;
    let path: [number, number][] | undefined, lat: number | undefined, lon: number | undefined;
    const pl = r.match(/<loc:posList>([^<]+)<\/loc:posList>/);
    if (pl) {
      const n = pl[1].trim().split(/\s+/).map(Number), pts: [number, number][] = [];
      for (let i = 0; i + 1 < n.length; i += 2) if (Number.isFinite(n[i]) && Number.isFinite(n[i + 1])) pts.push([n[i], n[i + 1]]);
      const step = Math.max(1, Math.ceil(pts.length / 60));
      path = pts.filter((_, i) => i % step === 0 || i === pts.length - 1);
      const inside = path.filter(([a, b]) => inBounds(a, b));
      if (inside.length) [lat, lon] = inside[Math.floor(inside.length / 2)];
    }
    if (lat == null) {
      const p = r.match(/<loc:latitude>([-\d.]+)<\/loc:latitude>\s*<loc:longitude>([-\d.]+)<\/loc:longitude>/);
      if (p) { lat = +p[1]; lon = +p[2]; }
    }
    if (lat == null || lon == null || !inBounds(lat, lon)) continue;
    const periods: [number, number][] = [];
    for (const v of r.matchAll(/<com:startOfPeriod>([^<]+)<\/com:startOfPeriod>\s*<com:endOfPeriod>([^<]+)<\/com:endOfPeriod>/g)) { const a = ts(v[1]), b = ts(v[2]); if (a && b) periods.push([a, b]); }
    const comments = [...r.matchAll(/<sit:generalPublicComment>[\s\S]*?<com:value lang="nl">([^<]*)<\/com:value>/g)].map((c) => plain(unxml(c[1]), 300)).filter((c) => c && !/^https?:\/\//.test(c));
    const lanes = [val(r, 'sit:numberOfOperationalLanes'), val(r, 'loc:originalNumberOfLanes')].map(Number);
    out.push({
      id, situation: sid || id, type, lat, lon, path: path && path.length > 1 ? path : undefined,
      start: ts(val(r, 'com:overallStartTime')), end: ts(val(r, 'com:overallEndTime')), periods,
      bron: r.match(/<sit:source>[\s\S]*?<com:value lang="nl">([^<]*)<\/com:value>/)?.[1]?.trim(), cause: val(r, 'sit:causeType'),
      sub: SUB.map((t) => val(r, t)).find(Boolean), road: val(r, 'sit:roadOrJunctionNumber'), comments,
      lanes: lanes.every((n) => Number.isFinite(n) && n > 0) ? [lanes[0], lanes[1]] : undefined, limit: Number(val(r, 'sit:temporarySpeedLimit')) || undefined,
    });
  }
  return out;
}

/** Every <sit:situation> in a gzipped DATEX II file, read in pieces so a large file never sits in memory as one text. */
export async function eachSituation(gz: Buffer, fn: (xml: string) => void): Promise<void> {
  const z = createGunzip(), dec = new StringDecoder('utf8'); let buf = '';
  const take = () => { let i; while ((i = buf.indexOf('</sit:situation>')) >= 0) { const s = buf.lastIndexOf('<sit:situation ', i); fn(buf.slice(s >= 0 ? s : 0, i)); buf = buf.slice(i + 16); } };
  await new Promise<void>((resolve, reject) => {
    z.on('data', (c: Buffer) => { buf += dec.write(c); take(); });
    z.on('end', () => { buf += dec.end(); take(); resolve(); });
    z.on('error', reject);
    z.end(gz);
  });
}

// ---------------------------------------------------------------- titels in het Nederlands
const TITLE: Record<string, string> = {
  Accident: 'Ongeval', VehicleObstruction: 'Stilstaand voertuig', GeneralObstruction: 'Obstakel op de weg', AbnormalTraffic: 'File',
  RoadOrCarriagewayOrLaneManagement: 'Verkeersmaatregel', ReroutingManagement: 'Omleiding', MaintenanceWorks: 'Wegwerkzaamheden', ConstructionWorks: 'Bouwwerkzaamheden',
  PublicEvent: 'Evenement', SpeedManagement: 'Lagere maximumsnelheid', GeneralNetworkManagement: 'Verkeersmaatregel',
};
const SUBTITLE: Record<string, string> = {
  brokenDownVehicle: 'Pechgeval', objectOnTheRoad: 'Voorwerp op de weg', stationaryTraffic: 'File', queuingTraffic: 'File', slowTraffic: 'Langzaam verkeer',
  roadClosed: 'Weg afgesloten', carriagewayClosures: 'Rijbaan afgesloten', laneClosures: 'Rijstrook afgesloten', lanesDeviated: 'Rijstroken verlegd', narrowLanes: 'Smallere rijstroken',
  maintenanceWork: 'Onderhoud aan de weg', resurfacingWork: 'Nieuw asfalt', overheadWorks: 'Werk boven de weg', installationWork: 'Installatiewerk', repairWork: 'Reparatie aan de weg',
  roadsideWork: 'Werk naast de weg', roadworks: 'Wegwerkzaamheden', constructionWork: 'Bouwwerkzaamheden', roadWideningWork: 'Verbreding van de weg',
  market: 'Markt', sportsMeeting: 'Sportevenement', footballMatch: 'Voetbalwedstrijd', bicycleRace: 'Wielerwedstrijd', marathon: 'Hardloopwedstrijd',
  waterSportsMeeting: 'Watersportevenement', festival: 'Festival', fair: 'Braderie', funfair: 'Kermis', concert: 'Concert', majorEvent: 'Groot evenement',
  bridgeSwingInOperation: 'Brug open', bridgeOpen: 'Brug open',
};
export const titleOf = (r: Rec) => {
  let t = (r.sub && r.sub !== 'other' && SUBTITLE[r.sub]) || TITLE[r.type] || 'Verkeersmaatregel';
  if (r.type === 'SpeedManagement' && r.limit) t = `Tijdelijk ${r.limit} km/u`;
  if (r.type === 'RoadOrCarriagewayOrLaneManagement' && /roadMaintenance|roadworks|constructionWork/i.test(r.cause ?? '')) t += ' voor werkzaamheden';
  return r.road && r.type !== 'PublicEvent' ? `${t} · ${r.road}` : t;
};
const EVENT_KIND: Record<string, EventKind> = {
  market: 'market', sportsMeeting: 'sports', footballMatch: 'sports', bicycleRace: 'sports', marathon: 'sports', waterSportsMeeting: 'sports',
  concert: 'concert', festival: 'festival', fair: 'festival', funfair: 'festival', majorEvent: 'festival',
};
/** How much a record says, to pick one per situation: an accident before a closure before a detour or speed limit. */
const RANK = ['Accident', 'VehicleObstruction', 'GeneralObstruction', 'AbnormalTraffic', 'PublicEvent', 'MaintenanceWorks', 'ConstructionWorks', 'RoadOrCarriagewayOrLaneManagement', 'ReroutingManagement', 'SpeedManagement', 'GeneralNetworkManagement'];
const bestOf = (rs: Rec[]) => [...rs].sort((a, b) => RANK.indexOf(a.type) - RANK.indexOf(b.type))[0];
/** The period of a record that runs now or comes next. */
export function window(r: Rec, now: number): [number | undefined, number | undefined] {
  const p = r.periods.filter(([, b]) => b >= now).sort((x, y) => x[0] - y[0])[0];
  return p ? p : [r.start, r.end];
}
const detailOf = (r: Rec) => {
  const bits = [...new Set(r.comments.filter((c) => c.length > 3))].slice(0, 2);
  if (r.lanes && r.lanes[0] < r.lanes[1]) bits.push(`${r.lanes[0]} van ${r.lanes[1]} rijstroken open`);
  return bits.join(' · ') || undefined;
};
const bySituation = (rs: Rec[]) => { const m = new Map<string, Rec[]>(); for (const r of rs) (m.get(r.situation) ?? m.set(r.situation, []).get(r.situation)!).push(r); return [...m.values()]; };

// ---------------------------------------------------------------- 1. ongevallen, pech, files en afsluitingen, nu
const INCIDENT = new Set(['Accident', 'VehicleObstruction', 'GeneralObstruction', 'AbnormalTraffic']);
export function trafficEvents(rs: Rec[], now: number): CityEvent[] {
  const out: CityEvent[] = [];
  for (const group of bySituation(rs)) {
    // de spitsstrook die open is en een lagere snelheid alleen zijn geen afsluiting
    const useful = group.filter((r) => !(r.sub === 'hardShoulderRunningInOperation' || r.sub === 'useOfSpecifiedLanesOrCarriagewaysAllowed' || r.type === 'SpeedManagement' || (r.type === 'GeneralNetworkManagement' && !/bridge/i.test(r.sub ?? ''))));
    const r = bestOf(useful); if (!r) continue;
    const [start, end] = window(r, now);
    if ((start && start > now + 10 * MIN) || (end && end < now)) continue;
    const incident = INCIDENT.has(r.type), bridge = r.type === 'GeneralNetworkManagement';
    out.push({
      id: `ndw:${r.situation}`, kind: bridge ? 'bridge' : incident ? 'traffic' : 'road-closure', source: 'ndw-verkeer', title: titleOf(r), detail: detailOf(r),
      lat: r.lat, lon: r.lon, t: start ?? now, start, end, severity: r.type === 'Accident' ? 1 : 0, basis: 'observed', url: URL_INFO,
      expires: end ?? now + (incident ? 30 * MIN : 6 * HOUR), props: { path: r.path, bron: r.bron, weg: r.road },
    });
  }
  return out;
}

// ---------------------------------------------------------------- 2. bruggen die opengaan
export function bridgeEvents(rs: Rec[], now: number, ahead = 2 * HOUR): CityEvent[] {
  const out: CityEvent[] = [];
  for (const r of rs) {
    if (r.type !== 'GeneralNetworkManagement' || !/bridge/i.test(r.sub ?? '')) continue;
    const [start, end] = window(r, now);
    if (!start || !end || end < now || start > now + ahead) continue;
    out.push({ id: `ndw-brug:${r.id}`, kind: 'bridge', source: 'ndw-brugopeningen', title: start <= now ? 'Brug open voor de scheepvaart' : 'Brug gaat open voor de scheepvaart',
      lat: r.lat, lon: r.lon, t: start, start, end, severity: 0, basis: 'scheduled', url: BRUG_INFO, expires: end, props: { bron: 'NDW, planning brugopeningen' } });
  }
  return out;
}

// ---------------------------------------------------------------- 3. wegwerkzaamheden en evenementen, de komende dagen
const WORKS = new Set(['MaintenanceWorks', 'ConstructionWorks']);
export function plannedEvents(rs: Rec[], now: number): CityEvent[] {
  const out: CityEvent[] = [];
  for (const group of bySituation(rs)) {
    const ev = group.find((r) => r.type === 'PublicEvent'), works = group.find((r) => WORKS.has(r.type))
      ?? group.find((r) => r.type === 'RoadOrCarriagewayOrLaneManagement' && /roadMaintenance|roadworks|constructionWork/i.test(r.cause ?? ''));
    const r = ev ?? works; if (!r) continue;
    const [start, end] = window(r, now);
    if (end && end < now) continue;
    if (start && start > now + (ev ? 14 : 3) * DAY) continue;
    const closure = group.find((x) => x.type === 'RoadOrCarriagewayOrLaneManagement');
    const kind: EventKind = ev ? EVENT_KIND[ev.sub ?? ''] ?? 'community' : 'construction';
    const place = r.bron?.replace(/^Gemeente /, '');
    out.push({
      id: `ndw-plan:${r.situation}`, kind, source: 'ndw-werkzaamheden', title: titleOf(r) + (ev && place ? ` in ${place}` : ''),
      detail: [detailOf(r), closure && closure !== r ? titleOf(closure) : undefined].filter(Boolean).join(' · ') || undefined,
      lat: r.lat, lon: r.lon, place: ev ? place : undefined, t: start ?? now, start, end, severity: 0, basis: 'scheduled', url: WERK_INFO, expires: end ?? now + DAY,
      props: { path: (works ?? closure)?.path, bron: r.bron, weg: r.road },
    });
  }
  return out;
}

async function feed(ctx: AdapterContext, file: string, maxBytes: number, fresh = 90e3): Promise<Rec[]> {
  const gz = await shared(ctx, NDW + file, fresh, { timeoutMs: 120e3, maxBytes }), out: Rec[] = [];
  await eachSituation(gz, (s) => { if (s.includes('<loc:')) out.push(...records(s)); });
  return out;
}

export default defineAdapter([
  {
    id: 'ndw-verkeer', intervalMs: 2 * MIN, staleAfterMs: 15 * MIN,
    async poll(ctx: AdapterContext) {
      const lists = await Promise.allSettled(['actueel_beeld.xml.gz', 'veiligheidsgerelateerde_informatie_srti.xml.gz', 'tijdelijke_verkeersmaatregelen_afsluitingen.xml.gz'].map((f) => feed(ctx, f, 10e6)));
      if (lists.every((l) => l.status === 'rejected')) throw (lists[0] as PromiseRejectedResult).reason;
      const all = lists.flatMap((l) => (l.status === 'fulfilled' ? l.value : [])), seen = new Set<string>();
      ctx.setEvents(trafficEvents(all.filter((r) => !seen.has(r.id) && seen.add(r.id)), Date.now()));
    },
  },
  {
    id: 'ndw-brugopeningen', intervalMs: 5 * MIN, staleAfterMs: 30 * MIN,
    async poll(ctx: AdapterContext) { ctx.setEvents(bridgeEvents(await feed(ctx, 'planningsfeed_brugopeningen.xml.gz', 10e6, 4 * MIN), Date.now())); },
  },
  {
    id: 'ndw-werkzaamheden', intervalMs: HOUR, staleAfterMs: 4 * HOUR,
    async poll(ctx: AdapterContext) { ctx.setEvents(plannedEvents(await feed(ctx, 'planningsfeed_wegwerkzaamheden_en_evenementen.xml.gz', 40e6, 50 * MIN), Date.now())); },
  },
]);
