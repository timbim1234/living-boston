// After Living Eindhoven (github.com/jdungen/living-eindhoven), MIT License: the copyright notice is in cities/_nl/README.md.
import { defineAdapter, ts, type AdapterContext } from '../../../../server/src/core/adapter.ts';
import { inBounds, type Entity } from '../../../../shared/model.ts';
import { readings } from '../../../../server/src/adapters/env/_readings.ts';

/**
 * Luchtkwaliteit van Luchtmeetnet (RIVM, GGD Amsterdam en de provincies): de officiële meetstations, uurgemiddelden en
 * de luchtkwaliteitsindex (LKI, 1 tot 11). Open API zonder sleutel, redelijk gebruik: hooguit 100 verzoeken per 5 minuten
 * (api-docs.luchtmeetnet.nl). Twee verzoeken per station elke 20 minuten blijft daar ruim onder.
 * Welke stations in het kader liggen, zoekt de feed zelf uit: de lijst van alle stations (zo'n 100) en hun plek worden
 * een week bewaard en per ronde hooguit 40 tegelijk opgevraagd, zodat ook de eerste ronde onder de grens blijft.
 */
const LMN = 'https://api.luchtmeetnet.nl/open_api';
type Station = { name: string; lat: number; lon: number; type: string };
/** The stations in the frame, and whether the place of every station is known (so an empty list is the answer, not a gap). */
async function stations(ctx: AdapterContext): Promise<{ inFrame: string[]; complete: boolean }> {
  let all = ctx.cacheGet<string[]>('all');
  if (!all) {
    all = [];
    for (let page = 1, last = 1; page <= last && page <= 20; page++) {
      const d = await ctx.json(`${LMN}/stations?page=${page}&order_by=number`); last = d.pagination?.last_page ?? 1;
      all.push(...(d.data ?? []).map((x: any) => String(x.number)));
    }
    if (all.length) ctx.cacheSet('all', all, 7 * 864e5);
  }
  let asked = 0;
  for (const nr of all) {
    if (ctx.cacheGet<Station>('st:' + nr) || asked >= 40) continue;
    asked++;
    try {
      const d = (await ctx.json(`${LMN}/stations/${nr}`)).data, [lon, lat] = d.geometry.coordinates;
      ctx.cacheSet('st:' + nr, { name: d.location, lat, lon, type: d.type }, 7 * 864e5);
    } catch { /* volgende ronde opnieuw */ }
  }
  return { inFrame: all.filter((nr) => { const st = ctx.cacheGet<Station>('st:' + nr); return st && inBounds(st.lat, st.lon); }), complete: all.every((nr) => ctx.cacheGet<Station>('st:' + nr)) };
}
const NAME: Record<string, string> = { PM25: 'PM2,5', PM10: 'PM10', NO2: 'NO₂', O3: 'Ozon', NO: 'NO', FN: 'Roet', SO2: 'SO₂', CO: 'CO', NH3: 'Ammoniak' };
const TYPE: Record<string, string> = { Traffic: 'Verkeersstation', Regional: 'Regionaal station', Municipal: 'Stadsstation', Industrial: 'Industriestation', Other: 'Meetstation' };
/** LKI 1-11, in de banden die Luchtmeetnet gebruikt */
export const lkiBand = (v: number) => (v <= 3 ? 'Goed' : v <= 6 ? 'Matig' : v <= 8 ? 'Onvoldoende' : v <= 10 ? 'Slecht' : 'Zeer slecht');
const iso = (t: number) => new Date(t).toISOString().slice(0, 19) + 'Z';

export default defineAdapter({
  id: 'luchtmeetnet',
  intervalMs: 20 * 60e3,   // uurwaarden, enkele minuten na het hele uur gepubliceerd
  staleAfterMs: 4 * 3600e3,
  async poll(ctx) {
    const now = Date.now(), q = `start=${iso(now - 4 * 3600e3)}&end=${iso(now)}&order_by=timestamp_measured&order_direction=desc`, out: Entity[] = [];
    const { inFrame, complete } = await stations(ctx);
    // geen officieel meetstation in het kader (Zwolle, Amersfoort): dat is een antwoord, geen storing
    if (!inFrame.length && complete) { ctx.log('geen meetstation van Luchtmeetnet in het kader'); ctx.setEntities([]); return; }
    for (const nr of inFrame) {
      try {
        const st = ctx.cacheGet<Station>('st:' + nr)!;
        const m = (await ctx.json(`${LMN}/measurements?station_number=${nr}&${q}`)).data ?? [], latest = new Map<string, any>();
        for (const x of m) if (!latest.has(x.formula) || x.timestamp_measured > latest.get(x.formula).timestamp_measured) latest.set(x.formula, x);
        const lki = ((await ctx.json(`${LMN}/lki?station_number=${nr}&${q}`)).data ?? [])[0];
        const rows = [...latest.values()].filter((x) => NAME[x.formula] && +x.value >= 0);   // een meter rond nul kan iets onder nul geven
        if (!rows.length) continue;
        const t = Math.max(...rows.map((x) => ts(x.timestamp_measured)!));
        out.push({
          id: 'luchtmeetnet:' + nr, kind: 'sensor', source: 'luchtmeetnet', basis: 'observed', label: `Luchtmeetstation ${st.name}`, lat: st.lat, lon: st.lon, t,
          props: {
            readings: readings([...(lki ? [['Luchtkwaliteitsindex (1-11)', +lki.value, ''] as [string, number, string]] : []), ...rows.map((x): [string, number, string] => [NAME[x.formula], +x.value, 'µg/m³'])]),
            status: lki ? `Luchtkwaliteit ${lkiBand(+lki.value).toLowerCase()}` : undefined, station: TYPE[st.type] ?? st.type,
            url: `https://www.luchtmeetnet.nl/meetpunt/${nr}`,
          },
        });
      } catch { /* één station dat niet antwoordt, houdt de rest niet tegen */ }
    }
    if (!out.length) throw new Error('geen recente metingen van Luchtmeetnet in het kader');
    ctx.setEntities(out);
  },
});
