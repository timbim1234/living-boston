import { defineAdapter, ts, xmlAll, xmlText, type AdapterContext } from '../../../../server/src/core/adapter.ts';
import { BOUNDS, type CityEvent } from '../../../../shared/model.ts';

/**
 * Weerwaarschuwingen (code geel, oranje, rood) van het KNMI en Rijkswaterstaat, via de Atom-feed van MeteoAlarm voor
 * Nederland (CC BY 4.0, zonder sleutel). De feed is per provincie; welke provincie bij de stad hoort, vraagt deze bron één
 * keer aan de Locatieserver van PDOK (het midden van het kader). Code groen ("geen waarschuwingen") blijft weg.
 * Een waarschuwing geldt voor de hele provincie, dus ze heeft geen plek op de kaart; ze staat in wat er gebeurt.
 */
const FEED = 'https://feeds.meteoalarm.org/feeds/meteoalarm-legacy-atom-netherlands';
const PDOK = 'https://api.pdok.nl/bzk/locatieserver/search/v3_1/reverse';
const LEVEL: Record<string, [string, 1 | 2 | 3]> = { Moderate: ['geel', 1], Severe: ['oranje', 2], Extreme: ['rood', 3] };
const EVENT: [RegExp, string][] = [
  [/thunder/i, 'onweer'], [/wind/i, 'wind'], [/rain|flood/i, 'regen'], [/snow|ice/i, 'sneeuw en gladheid'], [/fog/i, 'mist'],
  [/high.temp|heat/i, 'hitte'], [/low.temp|cold/i, 'kou'], [/coastal/i, 'hoogwater aan de kust'], [/forest|fire/i, 'natuurbrand'], [/avalanche/i, 'lawines'],
];

export function warnings(xml: string, areas: string[], now: number): CityEvent[] {
  const out: CityEvent[] = [], want = areas.map((a) => a.toLowerCase());
  for (const { inner } of xmlAll(xml, 'entry')) {
    const area = xmlText(inner, 'cap:areaDesc'), sev = LEVEL[xmlText(inner, 'cap:severity')];
    if (!sev || !want.includes(area.toLowerCase())) continue;
    const start = ts(xmlText(inner, 'cap:onset')) ?? ts(xmlText(inner, 'cap:effective')), end = ts(xmlText(inner, 'cap:expires'));
    if (end && end < now) continue;
    const ev = xmlText(inner, 'cap:event'), what = EVENT.find(([rx]) => rx.test(ev))?.[1] ?? 'het weer';
    const id = xmlText(inner, 'cap:identifier') || `${area}:${ev}:${start}`;
    out.push({ id: `meteoalarm:${id}`, kind: 'weather-alert', source: 'meteoalarm', title: `Code ${sev[0]} voor ${what}`, detail: `Waarschuwing voor ${area}`,
      place: area, t: ts(xmlText(inner, 'cap:sent')) ?? now, start, end, severity: sev[1], basis: 'observed', url: 'https://www.knmi.nl/nederland-nu/weer/waarschuwingen',
      expires: end ?? now + 12 * 3600e3, props: { gebied: area, niveau: sev[0] } });
  }
  return out;
}

async function province(ctx: AdapterContext): Promise<string> {
  const hit = ctx.cacheGet<string>('provincie'); if (hit) return hit;
  const lat = (BOUNDS.south + BOUNDS.north) / 2, lon = (BOUNDS.west + BOUNDS.east) / 2;
  const d = await ctx.json(`${PDOK}?lat=${lat.toFixed(5)}&lon=${lon.toFixed(5)}&type=gemeente&rows=1&fl=provincienaam`, { timeoutMs: 15e3, maxBytes: 200e3 });
  const p = d?.response?.docs?.[0]?.provincienaam;
  if (typeof p !== 'string' || !p) throw new Error('PDOK gaf geen provincie voor het midden van het kader');
  ctx.cacheSet('provincie', p, 30 * 86400e3);
  return p;
}

export default defineAdapter({
  id: 'meteoalarm',
  intervalMs: 10 * 60e3,
  async poll(ctx: AdapterContext) {
    const p = await province(ctx);
    // het IJsselmeergebied heeft eigen waarschuwingen (wind, hoogwater) voor de steden aan het water
    const areas = [p, ...(p === 'Flevoland' || p === 'Noord-Holland' || p === 'Overijssel' ? ['IJsselmeergebied'] : [])];
    ctx.setEvents(warnings(await ctx.text(FEED, { timeoutMs: 20e3, maxBytes: 3e6 }), areas, Date.now()));
  },
});
