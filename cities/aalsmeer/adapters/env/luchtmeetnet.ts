// After Living Eindhoven (github.com/jdungen/living-eindhoven), MIT License: the copyright notice is in cities/aalsmeer/README.md.
import { defineAdapter, ts } from '../../../../server/src/core/adapter.ts';
import { inBounds, type Entity } from '../../../../shared/model.ts';
import { readings } from '../../../../server/src/adapters/env/_readings.ts';

/**
 * Luchtkwaliteit van Luchtmeetnet (RIVM, GGD Amsterdam en de provincies): de officiële meetstations, uurgemiddelden en
 * de luchtkwaliteitsindex (LKI, 1 tot 11). Open API zonder sleutel, redelijk gebruik: hooguit 100 verzoeken per 5 minuten
 * (api-docs.luchtmeetnet.nl). Twee verzoeken per station elke 20 minuten blijft daar ruim onder.
 * De stations in het kader staan hieronder: 14 (op 14-12-2026 nagelopen tegen alle 103 stations).
 */
const LMN = 'https://api.luchtmeetnet.nl/open_api';
export const STATIONS = ['NL49565', 'NL49564', 'NL49561', 'NL49022', 'NL49021', 'NL49020', 'NL49019', 'NL49017', 'NL49016', 'NL49014', 'NL49012', 'NL49007', 'NL49003', 'NL49002'];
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
    for (const nr of STATIONS) {
      try {
        let st = ctx.cacheGet<{ name: string; lat: number; lon: number; type: string }>('st:' + nr);
        if (!st) {
          const d = (await ctx.json(`${LMN}/stations/${nr}`)).data, [lon, lat] = d.geometry.coordinates;
          st = { name: d.location, lat, lon, type: d.type }; ctx.cacheSet('st:' + nr, st, 7 * 864e5);
        }
        if (!inBounds(st.lat, st.lon)) continue;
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
