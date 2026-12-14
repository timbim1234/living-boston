import { defineAdapter, xmlAll, xmlText, ts, type AdapterContext } from '../../../../server/src/core/adapter.ts';
import { inBounds, type CityEvent, type EventKind } from '../../../../shared/model.ts';
import { gemeenten, wktMiddle } from '../_gemeenten.ts';

/**
 * Bouwplannen en vergunningen: de officiële bekendmakingen van de gemeenten in het kader (Gemeenteblad, via de
 * SRU-zoekdienst van KOOP op repository.overheid.nl). Een bekendmaking over een plek draagt haar locatie
 * (overheidwetgeving:locatiegebied, in WGS84); die zonder locatie, zoals verordeningen, blijven weg.
 * Per gemeente de bekendmakingen van de laatste 14 dagen, elk uur.
 */
const SRU = 'https://repository.overheid.nl/sru', DAYS = 14, PAGE = 100, MAX_PAGES = 8;
const esc = (s: string) => s.replace(/"/g, '');
const kindOf = (type: string, title: string): EventKind => {
  const s = `${type} ${title}`.toLowerCase();
  if (/bestemmingsplan|omgevingsplan|ruimtelijk|projectbesluit|voorbereidingsbesluit|structuurvisie|omgevingsvisie/.test(s)) return 'development';
  if (/drank|horeca|exploitatie|terras|speelautomat|seksinrichting|standplaats|markt/.test(s)) return 'business';
  return 'permit';
};
const ent = (s: string) => s.replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#0?39;|&apos;/g, "'");
const label = (type: string) => type ? type[0].toUpperCase() + type.slice(1) : 'Bekendmaking';

export default defineAdapter({
  id: 'bekendmakingen',
  intervalMs: 3600e3,
  async poll(ctx: AdapterContext) {
    // No data layer yet: an error, not an empty success, so the scheduler does not keep "nothing" for an hour.
    const GEMEENTEN = gemeenten();
    if (!GEMEENTEN.length) throw new Error('geen gemeenten: static/stats/buurten.json ontbreekt (draai de bake)');
    const since = new Date(Date.now() - DAYS * 86400e3).toISOString().slice(0, 10), out: CityEvent[] = [], seen = new Set<string>();
    for (const g of GEMEENTEN) {
      const q = `c.product-area==officielepublicaties AND w.publicatienaam="Gemeenteblad" AND dt.creator="${esc(g)}" AND dt.available>="${since}"`;
      for (let page = 0; page < MAX_PAGES; page++) {
        const xml = await ctx.text(`${SRU}?query=${encodeURIComponent(q)}&maximumRecords=${PAGE}&startRecord=${page * PAGE + 1}`, { timeoutMs: 40000 });
        const recs = xmlAll(xml, 'sru:record');
        for (const { inner } of recs) {
          const id = xmlText(inner, 'dcterms:identifier'); if (!id || seen.has(id)) continue;
          const where = xmlAll(inner, 'overheidwetgeving:locatiegebied').map((x) => wktMiddle(x.inner)).find((p) => p && inBounds(p.lat, p.lon));
          if (!where) continue;
          seen.add(id);
          const title = ent(xmlText(inner, 'dcterms:title')), type = ent(xmlText(inner, 'dcterms:type')), day = ts(xmlText(inner, 'dcterms:available')) ?? Date.now();
          out.push({ id: 'bekendmakingen:' + id, kind: kindOf(type, title), source: 'bekendmakingen', title, detail: `${label(type)}, gemeente ${g}`, lat: where.lat, lon: where.lon, place: g,
            t: day, start: day, severity: 0, basis: 'observed', url: xmlText(inner, 'gzd:preferredUrl') || undefined, expires: day + (DAYS + 1) * 86400e3, props: { type, gemeente: g } });
        }
        if (recs.length < PAGE) break;
      }
    }
    ctx.setEvents(out);
  },
});
