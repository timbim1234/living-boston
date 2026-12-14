import { defineAdapter, ts, type AdapterContext } from '../../../../server/src/core/adapter.ts';
import { BOUNDS, inBounds, type CityEvent, type EventKind } from '../../../../shared/model.ts';

/**
 * Concerten, theater, film en wedstrijden met kaartverkoop via Ticketmaster (Discovery API v2): van Ziggo Dome en
 * Johan Cruijff ArenA tot de zalen in Zwolle. Een gratis sleutel geeft 5.000 vragen per dag; zonder sleutel
 * (TICKETMASTER_API_KEY) blijft deze bron uit. Elk uur de komende 7 dagen, binnen het kader.
 */
const K: Record<string, EventKind> = { Music: 'concert', 'Arts & Theatre': 'theater', Sports: 'sports', Film: 'film', Miscellaneous: 'community' };
const iso = (d: number) => new Date(Date.now() + d * 86400e3).toISOString().slice(0, 19) + 'Z';
export default defineAdapter({
  id: 'ticketmaster-nl',
  intervalMs: 3600e3,
  requires: ['TICKETMASTER_API_KEY'],
  async poll(ctx: AdapterContext) {
    const b = BOUNDS, lat = (b.south + b.north) / 2, lon = (b.west + b.east) / 2;
    const km = Math.ceil(Math.hypot((b.north - b.south) * 111, (b.east - b.west) * 111 * Math.cos((lat * Math.PI) / 180)) / 2);
    const out: CityEvent[] = [], key = encodeURIComponent(ctx.secret('TICKETMASTER_API_KEY')!);
    for (let page = 0; page < 3; page++) {
      const d = await ctx.json(`https://app.ticketmaster.com/discovery/v2/events.json?apikey=${key}&latlong=${lat.toFixed(4)},${lon.toFixed(4)}&radius=${km}&unit=km&locale=nl-nl&size=100&page=${page}&sort=date,asc&startDateTime=${iso(-0.25)}&endDateTime=${iso(7)}`);
      for (const e of d._embedded?.events ?? []) {
        const v = e._embedded?.venues?.[0], vl = +v?.location?.latitude, vo = +v?.location?.longitude, start = ts(e.dates?.start?.dateTime);
        if (!start || !Number.isFinite(vl) || !inBounds(vl, vo)) continue;
        const off = /cancel|postpone/.test(e.dates?.status?.code ?? '');
        out.push({ id: 'ticketmaster-nl:' + e.id, kind: K[e.classifications?.[0]?.segment?.name] ?? 'community', source: 'ticketmaster-nl', title: e.name, detail: off ? 'Afgelast of verplaatst' : v?.name,
          lat: vl, lon: vo, place: v?.name, t: start, start, severity: 1, basis: 'scheduled', url: e.url, expires: start + 6 * 3600e3, props: { venue: v?.name, cancelled: off || undefined } });
      }
      if (!(d.page?.totalPages > page + 1)) break;
    }
    ctx.setEvents(out);
  },
});
