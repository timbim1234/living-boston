import { defineAdapter, ts, type AdapterContext } from '../../../../server/src/core/adapter.ts';
import { BOUNDS, inBounds, type CityEvent } from '../../../../shared/model.ts';

/**
 * Meldingen openbare ruimte: de openbare kaart van Signalen, het meldingensysteem van de gemeente Amsterdam
 * (meldingen.amsterdam.nl). Per melding alleen de categorie, de plek en het moment; geen tekst en geen melder.
 * Buiten Amsterdam is de kaart leeg. De laatste 3 dagen, elke 15 minuten.
 */
const URL = 'https://api.meldingen.amsterdam.nl/signals/v1/public/signals/geography', KEEP = 3 * 86400e3;
export default defineAdapter({
  id: 'signalen-amsterdam',
  intervalMs: 15 * 60e3,
  async poll(ctx: AdapterContext) {
    const b = BOUNDS, d = await ctx.json(`${URL}?bbox=${b.west},${b.south},${b.east},${b.north}`, { timeoutMs: 60000, maxBytes: 60e6 }), now = Date.now(), out: CityEvent[] = [];
    for (const f of d?.features ?? []) {
      const [lon, lat] = f?.geometry?.coordinates ?? [], p = f?.properties ?? {}, t = ts(p.created_at);
      if (typeof lat !== 'number' || typeof lon !== 'number' || !inBounds(lat, lon) || !t || now - t > KEEP) continue;
      const cat = String(p.category?.name ?? 'Melding'), main = String(p.category?.parent?.name ?? '');
      out.push({ id: `signalen:${t}:${lat.toFixed(5)},${lon.toFixed(5)}:${p.category?.slug ?? ''}`, kind: '311', source: 'signalen-amsterdam', title: cat, detail: main && main !== cat ? main : undefined,
        lat, lon, t, start: t, severity: 0, basis: 'observed', expires: t + KEEP, props: { category: cat, main } });
    }
    ctx.setEvents(out);
  },
});
