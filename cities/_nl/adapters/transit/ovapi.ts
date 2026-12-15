import { defineAdapter } from '../../../../server/src/core/adapter.ts';
import { inBounds, type Entity } from '../../../../shared/model.ts';
import { gtfsRoutes, pb, unzip, vehiclePositions, type GtfsRoute } from '../../../../server/src/adapters/transit/_gtfs.ts';
import { csv, plain } from '../../../../server/src/core/adapter.ts';
import type { CityEvent } from '../../../../shared/model.ts';
import { shared } from '../_gedeeld.ts';
import { kindOf } from '../../../../server/src/adapters/transit/gtfs-rt.ts';

/**
 * Buses and trams in the frame, from OVapi's GTFS-realtime vehicle positions for the whole of the Netherlands. The
 * same as the engine's transit feed, with two Dutch differences: the static GTFS for the country is about 200 MB, past
 * the engine's 30 MB cap, so it is fetched with a larger cap once a day and only its route table is kept (in the cache, so
 * a restart does not fetch it again); and the operator is read from the vehicle id ("2026-12-14:CXX:M341:79").
 * Van dezelfde GTFS gaan de haltes in het kader mee (stops.txt), voor de tweede bron hier: ovapi-storingen, de
 * meldingen van de vervoerders (GTFS-realtime alerts: halte verplaatst, lijn rijdt niet), op de plek van de eerste
 * halte in het kader die ze noemen. Treinen staan niet in deze feed: NS publiceert ze niet bij OVapi.
 */
const VEHICLES = 'https://gtfs.ovapi.nl/nl/vehiclePositions.pb', GTFS = 'https://gtfs.ovapi.nl/nl/gtfs-nl.zip', ALERTS = 'https://gtfs.ovapi.nl/nl/alerts.pb';
const OPERATOR: Record<string, string> = { GVB: 'GVB', CXX: 'Connexxion', ARR: 'Arriva', EBS: 'EBS', QBUZZ: 'Qbuzz', KEOLIS: 'Keolis', RET: 'RET', HTM: 'HTM', SYNTUS: 'Syntus', TESO: 'TESO', NS: 'NS' };
const DAY = 24 * 3600e3;
let loading = false;
/** stop_id → [lat, lon, name] for the stops in the frame; shared with ovapi-storingen in this process */
type Stops = Record<string, [number, number, string]>;
let STOPS: Stops | undefined;
export function stopsIn(zip: Buffer): Stops {
  const out: Stops = {};
  for (const r of csv(unzip(zip, ['stops.txt'])['stops.txt'] ?? '')) {
    const lat = +r.stop_lat, lon = +r.stop_lon;
    if (r.stop_id && Number.isFinite(lat) && Number.isFinite(lon) && inBounds(lat, lon, 0.01)) out[r.stop_id] = [lat, lon, r.stop_name ?? ''];
  }
  return out;
}

/** GTFS-realtime ServiceAlerts as events at the first stop in the frame they name; the Dutch half of a "nl -- en" text. */
export function alertEvents(buf: Buffer, stops: Stops, now: number): CityEvent[] {
  const msg = (m: Map<number, any[]> | undefined, n: number) => { const v = m?.get(n)?.[0]; return Buffer.isBuffer(v) ? pb(v) : undefined; };
  const str = (m: Map<number, any[]> | undefined, n: number) => { const v = m?.get(n)?.[0]; return Buffer.isBuffer(v) ? v.toString('utf8') : undefined; };
  const text = (m: Map<number, any[]> | undefined) => { const tr = (m?.get(1) ?? []).filter((x) => Buffer.isBuffer(x)).map((x) => pb(x)); const t = tr.find((x) => /^nl/i.test(str(x, 2) ?? '')) ?? tr[0]; return plain((str(t, 1) ?? '').split(' -- ')[0], 400); };
  const out: CityEvent[] = [];
  for (const e of pb(buf).get(2) ?? []) {
    if (!Buffer.isBuffer(e)) continue;
    const ent = pb(e), a = msg(ent, 5); if (!a) continue;
    const bufs = (n: number) => (a.get(n) ?? []).filter((x): x is Buffer => Buffer.isBuffer(x));
    const at = bufs(5).map((x) => str(pb(x), 5)).map((id) => (id ? stops[id] : undefined)).find(Boolean); if (!at) continue;
    const periods = bufs(1).map((x) => pb(x)).map((p) => [Number(p.get(1)?.[0] ?? 0) * 1000, Number(p.get(2)?.[0] ?? 0) * 1000 || Infinity] as const);
    const p = periods.filter(([, b]) => b >= now).sort((x, y) => x[0] - y[0])[0] ?? (periods.length ? undefined : [0, Infinity] as const);
    if (!p || p[0] > now + 24 * 3600e3) continue;
    const head = text(msg(a, 10)), desc = text(msg(a, 11)), effect = Number(a.get(7)?.[0] ?? 0);
    if (!head) continue;
    out.push({ id: `ovapi-storingen:${str(ent, 1) ?? head.slice(0, 40)}`, kind: 'transit-alert', source: 'ovapi-storingen', title: head.length > 120 ? head.slice(0, 117) + '…' : head,
      detail: desc && desc !== head ? desc : undefined, lat: at[0], lon: at[1], place: at[2] || undefined, t: p[0] || now, start: p[0] || undefined, end: Number.isFinite(p[1]) ? p[1] : undefined,
      // "rijdt niet" (NO_SERVICE) telt mee in wat er gebeurt; een verplaatste halte niet
      severity: effect === 1 && p[0] <= now ? 1 : 0, basis: 'observed', url: str(msg(msg(a, 8), 1), 1) || undefined,
      expires: Number.isFinite(p[1]) ? p[1] : now + 6 * 3600e3, props: { halte: at[2] || undefined } });
  }
  return out;
}

const storingen = defineAdapter({
  id: 'ovapi-storingen',
  intervalMs: 5 * 60e3,
  async poll(ctx) {
    // de haltes komen van transit-ovapi; tot die er zijn, wacht deze bron zonder fout
    if (!STOPS) { ctx.log('wacht op de haltes uit de GTFS'); return; }
    ctx.setEvents(alertEvents(await shared(ctx, ALERTS, 4 * 60e3, { timeoutMs: 20e3, maxBytes: 10e6 }), STOPS, Date.now()));
  },
});

const voertuigen = defineAdapter({
  id: 'transit-ovapi',
  intervalMs: 15e3,
  staleAfterMs: 120e3,
  async poll(ctx) {
    const d = vehiclePositions(await shared(ctx, VEHICLES, 12e3, { timeoutMs: 12e3 })), now = Date.now();
    const routes = ctx.cacheGet<Record<string, GtfsRoute>>('routes');
    STOPS ??= ctx.cacheGet<Stops>('stops');
    if ((!routes || !STOPS) && !loading && !ctx.cacheGet('gtfs-tried')) {
      // fetched beside the polls, since it takes minutes; a failed download is tried again in half an hour, and until
      // then vehicles carry the line number in their id and ovapi-storingen waits. The zip is shared by the cities on
      // this machine (_gedeeld.ts), so four cities fetch it once.
      loading = true; ctx.cacheSet('gtfs-tried', true, 30 * 60e3);
      shared(ctx, GTFS, 20 * 3600e3, { timeoutMs: 15 * 60e3, maxBytes: 400e6 })
        .then((z) => { ctx.cacheSet('routes', gtfsRoutes(z), DAY); STOPS = stopsIn(z); ctx.cacheSet('stops', STOPS, DAY); })
        .catch((e) => ctx.log('GTFS niet opgehaald: ' + String(e?.message ?? e).slice(0, 120))).finally(() => { loading = false; });
    }
    const out: Entity[] = [];
    for (const v of d.vehicles) {
      // a margin of about a kilometre: the engine's 0.05 degrees would take in half of Amsterdam's trams
      if (!v.id || !inBounds(v.lat, v.lon, 0.01)) continue;
      const t = v.t ?? d.t ?? now; if (now - t > 10 * 60e3) continue;
      const [, op = '', line = ''] = v.id.split(':'), r = v.route ? routes?.[v.route] : undefined, kind = kindOf(r?.type);
      const short = r?.short ?? line.replace(/^M(?=\d)/, ''), agency = OPERATOR[op] ?? op;
      out.push({
        id: `transit-ovapi:${v.id}`, kind, source: 'transit-ovapi', basis: 'observed',
        label: kind === 'lightrail' ? `Tram ${short}` : short || agency,
        lat: v.lat, lon: v.lon, heading: v.bearing, speed: v.speed, t, expires: now + 90e3,
        props: { route: short || v.route, routeName: r?.name || undefined, agency, vehicle: v.label ?? v.id, color: r?.color, trip: v.trip },
      });
    }
    ctx.setEntities(out);
  },
});

export default [voertuigen, storingen];
