// After Living Eindhoven (github.com/jdungen/living-eindhoven), MIT License: the copyright notice is in cities/_nl/README.md.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { defineAdapter, plain, ts, type AdapterContext } from '../../../../server/src/core/adapter.ts';
import { CITY_DIR } from '../../../../server/src/core/load.ts';
import { BOUNDS, inBounds, type Entity } from '../../../../shared/model.ts';
import { readings } from '../../../../server/src/adapters/env/_readings.ts';

/**
 * Openbare laadpunten en parkeergarages, met hun actuele bezetting waar de bron die geeft.
 *
 * 1. Laadpunten: DOT-NL van het NDW, de landelijke open data van alle laadpaalexploitanten (dotnl.ndw.nu). Een vraag
 *    geeft hooguit 1000 punten, dus het kader wordt in vakken gevraagd en een vol vak nog eens in vieren gedeeld. Op de
 *    kaart komt per vak van ongeveer 250 m één laadpunt, plus elk snellaadpunt (50 kW of meer).
 * 2. Parkeergarages: het Nationaal Parkeerregister van de RDW (npropendata.rdw.nl), met vrije plaatsen van de garages
 *    die die melden.
 * Een status ouder dan 10 minuten geldt als onbekend.
 */
export const DOT_NL = 'ndw-dot-nl', RDW_PARKING = 'rdw-parking';
const MIN = 60e3, DAY = 24 * 60 * MIN, MAX_AGE = 10 * MIN;
const DOT_FEED = 'https://dotnl.ndw.nu/api/rest/geojson/dynamic-road-status/charge-point-data/v1/features';
const RDW_INDEX = 'https://npropendata.rdw.nl/parkingdata/v2';
const RDW_ID = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;
const CONNECTOR: Record<string, string> = { IEC_62196_T2: 'Type 2', IEC_62196_T2_COMBO: 'CCS', IEC_62196_T1: 'Type 1', IEC_62196_T1_COMBO: 'CCS (Type 1)', CHADEMO: 'CHAdeMO', DOMESTIC_F: 'Schuko', TESLA_S: 'Tesla' };

type Window = [west: number, south: number, east: number, north: number];
type Point = { lon: number; lat: number };
type Connector = { label: string; powerKw?: number; available?: number; total?: number };
/** Fresh in the provider's time, not the fetch time: a repeated cached answer cannot renew a status. */
export const fresh = (t: number, now: number) => Number.isFinite(t) && t > 0 && t <= now + MIN && now - t <= MAX_AGE;
const coordinate = (lat: unknown, lon: unknown): Point | undefined =>
  typeof lat === 'number' && typeof lon === 'number' && inBounds(lat, lon) ? { lat, lon } : undefined;
const int = (v: unknown, cap: number): v is number => typeof v === 'number' && Number.isInteger(v) && 0 <= v && v <= cap;
const updated = (v: unknown, now: number): number => {
  const t = (typeof v === 'string' && /(?:Z|[+-]\d\d:\d\d)$/i.test(v)) || (typeof v === 'number' && Number.isFinite(v)) ? ts(v) : undefined;
  return t && t > 0 && t <= now + MIN ? t : 0;
};

export function connectorOf(c: any, live: boolean): Connector | undefined {
  const label = typeof c?.connector_type === 'string' && Object.hasOwn(CONNECTOR, c.connector_type) ? CONNECTOR[c.connector_type] : undefined;
  if (!label) return;
  const powerKw = typeof c.power_max === 'number' && c.power_max > 0 && c.power_max <= 1e6 ? Math.round(c.power_max / 100) / 10 : undefined;
  const total = int(c.total, 1000) && c.total > 0 ? c.total : undefined;
  const available = live && total != null && int(c.available, total) ? c.available : undefined;
  return { label, powerKw, total, available };
}

export function charger(f: any, now: number): Entity | undefined {
  if (f?.type !== 'Feature' || f.geometry?.type !== 'Point' || !Array.isArray(f.geometry.coordinates) || typeof f.id !== 'string' || !/^[\w*-]{3,100}$/.test(f.id)) return;
  const [lon, lat] = f.geometry.coordinates, point = coordinate(lat, lon), p = f.properties;
  if (!point || p?.country !== 'NLD') return;
  const t = updated(p.last_updated, now), live = fresh(t, now);
  const operator = typeof p.operator_name === 'string' ? plain(p.operator_name, 80) : '';
  const address = typeof p.address === 'string' ? plain(p.address, 90) : '';
  const cs: Connector[] = Array.isArray(p.availabilities) ? p.availabilities.slice(0, 12).map((c: any) => connectorOf(c, live)).filter(Boolean) : [];
  const kw = Math.max(0, ...cs.map((c) => c.powerKw ?? 0));
  // the card lists readings as "name: value unit", so each kind of plug is one reading
  const rows = cs.slice(0, 6).map((c): [string, number | undefined, string] => {
    const name = c.label + (c.powerKw ? ` · ${c.powerKw} kW` : '');
    return c.available != null ? [name, c.available, `van ${c.total} vrij`] : [name, c.total, c.total === 1 ? 'aansluiting' : 'aansluitingen'];
  });
  return { id: DOT_NL + ':' + f.id, kind: 'ev', source: DOT_NL, basis: 'observed', label: (kw >= 50 ? 'Snellaadpunt' : 'Laadpunt') + (address ? ' · ' + address : ''), ...point, t,
    props: { readings: readings(rows), kw, aanbieder: operator || undefined, status: live ? undefined : 'Geen actuele status', url: 'https://www.ndw.nu/dataportalen/dot-nl' } };
}

const quarter = ([x0, y0, x1, y1]: Window): Window[] => {
  const xm = +((x0 + x1) / 2).toFixed(6), ym = +((y0 + y1) / 2).toFixed(6);
  return [[x0, y0, xm, ym], [xm, y0, x1, ym], [x0, ym, xm, y1], [xm, ym, x1, y1]];
};
function grid([x0, y0, x1, y1]: Window, n: number): Window[] {
  const xx = (i: number) => +(x0 + (x1 - x0) * i / n).toFixed(6), yy = (j: number) => +(y0 + (y1 - y0) * j / n).toFixed(6);
  return Array.from({ length: n * n }, (_, k) => [xx(k % n), yy(Math.floor(k / n)), xx(k % n + 1), yy(Math.floor(k / n) + 1)]);
}
async function batches<T, R>(items: T[], next: (x: T) => Promise<R>, cap: number, pauseMs = 0): Promise<R[]> {
  const out: R[] = [];
  for (let i = 0; i < items.length; i += cap) {
    if (pauseMs) await new Promise((resolve) => setTimeout(resolve, pauseMs));
    out.push(...await Promise.all(items.slice(i, i + cap).map(next)));
  }
  return out;
}
/** One site per ~250 m cell (the most powerful, then the lowest id, so pins do not jump with the live state), and every fast one. */
export function overviewChargers(sites: Iterable<Entity>): Entity[] {
  const best = new Map<string, Entity>(), fast = new Map<string, Entity>(), kw = (e: Entity) => (e.props.kw as number) ?? 0;
  for (const e of sites) {
    const key = `${Math.floor((e.lat - BOUNDS.south) * 111200 / 250)}:${Math.floor((e.lon - BOUNDS.west) * 68000 / 250)}`;
    if (kw(e) >= 50) fast.set(e.id, e);
    const p = best.get(key);
    if (!p || kw(e) > kw(p) || kw(e) === kw(p) && e.id < p.id) best.set(key, e);
  }
  return [...new Map([...fast, ...[...best.values()].map((e) => [e.id, e] as const)]).values()].slice(0, 4000);
}

async function chargers(ctx: AdapterContext) {
  let budget = 90;   // the boxes come from the city's bounds, never from a visitor
  async function box(w: Window): Promise<any[][]> {
    if (budget-- <= 0) return [];
    const r = await ctx.json(`${DOT_FEED}?bbox=${w.join(',')}`, { timeoutMs: 15e3, maxBytes: 2e6 });
    if (r?.type !== 'FeatureCollection' || !Array.isArray(r.features)) throw new Error('DOT-NL gaf geen lijst met punten');
    // a full box is cut in four, twice at most; past that it is kept as it is, as a selection
    if (r.features.length >= 1000 && (w[2] - w[0]) > 0.012) return (await batches(quarter(w), box, 2, 200)).flat();
    return [r.features];
  }
  const lists = (await batches(grid([BOUNDS.west, BOUNDS.south, BOUNDS.east, BOUNDS.north], 4), box, 2, 200)).flat();
  const now = Date.now(), all = new Map<string, Entity>();
  for (const list of lists) for (const f of list) {
    const e = charger(f, now);
    if (e && (all.get(e.id)?.t ?? -1) < e.t) all.set(e.id, e);
  }
  if (!all.size) throw new Error('DOT-NL gaf geen openbare laadpunten in het kader');
  // the card shows every plain property, so the sorting key becomes a readable line
  ctx.setEntities(overviewChargers(all.values()).map((e) => { const { kw, ...props } = e.props as any; return { ...e, props: { ...props, vermogen: kw ? `tot ${kw} kW` : undefined } }; }));
}

export interface Site extends Point { id: string; name: string; capacity?: number; t: number; dynamic: boolean }
const GARAGE = /\b(?:parkeergarage|garage|parkeerterrein|carpool|p\d)\b|\bp\+r\b/i;
const STREET = /straatparkeren|vergunninghouderszone|^rest\b|taxi|abonnement/i;
const displayPoint = (p: any) => p?.coordinatesType === 'WGS84' ? coordinate(p.latitude, p.longitude) : undefined;

/** The municipalities in the frame, as the data layer names them (cities/<CITY>/static/stats/buurten.json, made by cbs.py). */
const MUNICIPALITIES = (() => {
  try { return [...new Set((JSON.parse(readFileSync(join(CITY_DIR, 'static/stats/buurten.json'), 'utf8')).zones as any[]).map((z) => String(z[2])).filter(Boolean))]; } catch { return []; }
})();
const PLACE = MUNICIPALITIES.length ? new RegExp(`\\((?:${MUNICIPALITIES.map((m) => m.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})\\)$`, 'i') : /^$/;

/** Garages in the index that may lie in the frame: with a point inside it, or (without a point) named after a municipality in it. */
export function parkingCandidates(facilities: any[]): any[] {
  const by = new Map<string, any>();
  for (const p of facilities) {
    if (typeof p?.identifier !== 'string' || !RDW_ID.test(p.identifier) || typeof p.name !== 'string' || !p.name.trim() || STREET.test(p.name)) continue;
    if (!displayPoint(p.locationForDisplay) && !(PLACE.test(p.name) && GARAGE.test(p.name))) continue;
    by.set(p.identifier, p);
  }
  return [...by.values()].sort((a, b) => Number(!!b.dynamicDataUrl && b.limitedAccess === false) - Number(!!a.dynamicDataUrl && a.limitedAccess === false) || a.name.localeCompare(b.name)).slice(0, 120);
}

export function parkingSite(index: any, info: any, now: number): Site | undefined {
  const id = index.identifier;
  if (info?.identifier !== id || !RDW_ID.test(id)) return;
  const periodStart = updated(info.validityStartOfPeriod, now);
  if (!periodStart || (info.validityEndOfPeriod != null && typeof info.validityEndOfPeriod === 'number' && ts(info.validityEndOfPeriod)! <= now)) return;
  const specs = Array.isArray(info.specifications) ? info.specifications : [];
  const usage = specs.find((s: any) => /garage|terrein|p\+r|carpool|off.street/i.test(String(s?.usage ?? '')));
  if (!usage && !GARAGE.test(index.name)) return;
  const entrances = Array.isArray(info.accessPoints) ? info.accessPoints.slice(0, 10).flatMap((a: any) => Array.isArray(a?.accessPointLocation) ? a.accessPointLocation.slice(0, 4) : []) : [];
  const loc = displayPoint(info.locationForDisplay) ?? displayPoint(index.locationForDisplay) ?? entrances.map(displayPoint).find(Boolean);
  if (!loc) return;
  return { ...loc, id, name: plain(info.name || index.name, 100), capacity: int(usage?.capacity, 50000) ? usage.capacity : undefined, t: updated(index.staticDataLastUpdated, now),
    dynamic: index.limitedAccess === false && info.limitedAccess === false && index.dynamicDataUrl === `${RDW_INDEX}/dynamic/${id}` };
}

export function parkingStatus(site: Site, result: any, now: number): { t: number; free?: number; capacity?: number; closed?: boolean } | undefined {
  const d = result?.parkingFacilityDynamicInformation, s = d?.facilityActualStatus;
  if (!site.dynamic || d?.identifier !== site.id) return;
  const t = updated(s?.lastUpdated, now);
  if (!fresh(t, now)) return;
  if (s.open === false) return { t, closed: true };
  if (s.open !== true || !int(s.parkingCapacity, 50000) || s.parkingCapacity < 1 || !int(s.vacantSpaces, s.parkingCapacity) || (typeof s.full === 'boolean' && s.full !== (s.vacantSpaces === 0))) return;
  return { t, free: s.vacantSpaces, capacity: s.parkingCapacity };
}

async function garages(ctx: AdapterContext) {
  const cacheKey = 'public-locations-v2';
  let sites = ctx.cacheGet<Site[]>(cacheKey);
  if (!sites) {
    const index = await ctx.json(RDW_INDEX, { timeoutMs: 15e3, maxBytes: 7e6 });
    if (!Array.isArray(index?.ParkingFacilities)) throw new Error('de index van de RDW heeft geen lijst met garages');
    const candidates = parkingCandidates(index.ParkingFacilities), now = Date.now(), narrowed = await batches(candidates, async (p) => {
      try {
        const d = await ctx.json(`${RDW_INDEX}/static/${p.identifier}`, { timeoutMs: 5e3, maxBytes: 200e3 });
        return { site: parkingSite(p, d?.parkingFacilityInformation, now), failed: false };
      } catch { return { site: undefined, failed: true }; }
    }, 3);
    const deduped = new Map<string, Site>();
    for (const { site } of narrowed) {
      if (!site) continue;
      const key = site.name.toLocaleLowerCase('nl-NL').replace(/[^\p{L}\d]+/gu, ''), previous = deduped.get(key);
      if (!previous || site.dynamic && !previous.dynamic || site.dynamic === previous.dynamic && site.t > previous.t) deduped.set(key, site);
    }
    sites = [...deduped.values()];
    if (!sites.length) throw new Error('de RDW gaf geen openbare garages in het kader');
    ctx.cacheSet(cacheKey, sites, narrowed.some((x) => x.failed) ? 60 * MIN : DAY);
  }
  const dynamicSites = sites.filter((s) => s.dynamic).slice(0, 30);
  const responses = await batches(dynamicSites, async (s) => {
    try {
      const o = await ctx.json(`${RDW_INDEX}/dynamic/${s.id}`, { timeoutMs: 5e3, maxBytes: 60e3 });
      return [s.id, parkingStatus(s, o, Date.now())] as const;
    } catch { return [s.id, undefined] as const; }
  }, 2);
  const counts = new Map(responses);
  ctx.setEntities(sites.map((s): Entity => {
    const c = counts.get(s.id);
    return { id: RDW_PARKING + ':' + s.id, kind: 'parking', source: RDW_PARKING, basis: 'observed', label: s.name, lat: s.lat, lon: s.lon, t: c?.t ?? s.t,
      props: {
        readings: readings(c?.free != null ? [['Vrije plaatsen', c.free, `van ${c.capacity}`]] : [['Plaatsen volgens het register', s.capacity, '']]),
        status: c?.closed ? 'Gesloten volgens de bron' : c?.free != null ? undefined : 'Geen actuele bezetting',
        url: 'https://www.nationaalparkeerregister.nl/open-parkeerdata',
      } };
  }));
}

export default defineAdapter([
  { id: DOT_NL, intervalMs: 15 * MIN, staleAfterMs: 45 * MIN, poll: chargers },
  { id: RDW_PARKING, intervalMs: 5 * MIN, staleAfterMs: 15 * MIN, poll: garages },
]);
