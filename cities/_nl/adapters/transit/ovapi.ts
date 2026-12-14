import { defineAdapter } from '../../../../server/src/core/adapter.ts';
import { inBounds, type Entity } from '../../../../shared/model.ts';
import { gtfsRoutes, vehiclePositions, type GtfsRoute } from '../../../../server/src/adapters/transit/_gtfs.ts';
import { kindOf } from '../../../../server/src/adapters/transit/gtfs-rt.ts';

/**
 * Buses and trams around Aalsmeer, from OVapi's GTFS-realtime vehicle positions for the whole of the Netherlands. The
 * same as the engine's transit feed, with two Dutch differences: the static GTFS for the country is about 200 MB, past
 * the engine's 30 MB cap, so it is fetched with a larger cap once a day and only its route table is kept (in the cache, so
 * a restart does not fetch it again); and the operator is read from the vehicle id ("2026-12-14:CXX:M341:79").
 */
const VEHICLES = 'https://gtfs.ovapi.nl/nl/vehiclePositions.pb', GTFS = 'https://gtfs.ovapi.nl/nl/gtfs-nl.zip';
const OPERATOR: Record<string, string> = { GVB: 'GVB', CXX: 'Connexxion', ARR: 'Arriva', EBS: 'EBS', QBUZZ: 'Qbuzz', KEOLIS: 'Keolis', RET: 'RET', HTM: 'HTM', SYNTUS: 'Syntus', TESO: 'TESO', NS: 'NS' };
const DAY = 24 * 3600e3;
let loading = false;

export default defineAdapter({
  id: 'transit-ovapi',
  intervalMs: 15e3,
  staleAfterMs: 120e3,
  async poll(ctx) {
    const d = vehiclePositions(await ctx.buffer(VEHICLES, { timeoutMs: 12e3 })), now = Date.now();
    const routes = ctx.cacheGet<Record<string, GtfsRoute>>('routes');
    if (!routes && !loading && !ctx.cacheGet('routes-tried')) {
      // fetched beside the polls, since it takes minutes; a failed download is tried again in an hour, and until then
      // vehicles carry the line number in their id
      loading = true; ctx.cacheSet('routes-tried', true, 3600e3);
      ctx.buffer(GTFS, { timeoutMs: 15 * 60e3, maxBytes: 400e6 }).then((z) => ctx.cacheSet('routes', gtfsRoutes(z), DAY)).catch(() => {}).finally(() => { loading = false; });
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
