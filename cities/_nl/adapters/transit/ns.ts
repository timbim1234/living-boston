import { defineAdapter } from '../../../../server/src/core/adapter.ts';
import { inBounds, type Entity } from '../../../../shared/model.ts';
import { shared } from '../_gedeeld.ts';

/**
 * De treinen van NS (en de regionale treinen die NS volgt) waar ze nu rijden, uit de Virtual Train API van de NS API Portal
 * (apiportal.ns.nl, product Ns-App, gratis met een sleutel: NS_API_KEY). Elke trein geeft zijn plek, snelheid en richting,
 * maar geen lijn; de kaart zet hem op het spoor van de stad (shapes.json, route 'NS', door bake.py gelegd), en laat hem
 * daar tussen twee posities langs rijden. Eén download voor alle steden op deze machine (_gedeeld.ts), zodat vijf steden
 * de API één keer per halve minuut vragen in plaats van vijf keer.
 */
const VEHICLES = 'https://gateway.apiportal.ns.nl/virtual-train-api/api/vehicle';
/** Cars drawn per train: the feed gives no length, so a usual one for the type (a Sprinter of 4, an Intercity of 6). */
const CARS: Record<string, number> = { SPR: 4, IC: 6, ICD: 8, ARR: 3, EUR: 8, ICE: 8, NSI: 7 };
const TYPE: Record<string, string> ={ SPR: 'Sprinter', IC: 'Intercity', ICD: 'Intercity direct', ARR: 'Arriva', EUR: 'Eurostar', ICE: 'ICE', NSI: 'Internationaal' };

export interface Trein { treinNummer: number; ritId?: string; lat: number; lng: number; snelheid?: number; richting?: number; type?: string; bron?: string; horizontaleNauwkeurigheid?: number }

/** The trains in the frame as entities (a margin of about a kilometre, as the buses and trams). */
export function treinen(list: Trein[], now: number): Entity[] {
  const out: Entity[] = [];
  for (const t of list) {
    if (!Number.isFinite(t.lat) || !Number.isFinite(t.lng) || !inBounds(t.lat, t.lng, 0.01)) continue;
    const soort = TYPE[t.type ?? ''] ?? t.type ?? 'Trein', nr = String(t.treinNummer);
    out.push({
      id: `ns:${t.ritId ?? nr}`, kind: 'commuter', source: 'ns', basis: 'observed',
      label: `${soort} ${nr}`, lat: t.lat, lon: t.lng,
      heading: Number.isFinite(t.richting) ? t.richting : undefined,
      speed: Number.isFinite(t.snelheid) ? +(t.snelheid! / 3.6).toFixed(1) : undefined,   // km/h → m/s
      t: now, expires: now + 120e3,
      props: { route: 'NS', train: nr, agency: t.type === 'ARR' ? 'Arriva' : 'NS', soort, color: t.type === 'ARR' ? '#1fa9bd' : '#FFC917', emu: true, cars: CARS[t.type ?? ''] ?? 4 },
    });
  }
  return out;
}

export default defineAdapter({
  id: 'ns',
  intervalMs: 30e3,
  staleAfterMs: 180e3,
  requires: ['NS_API_KEY'],
  async poll(ctx) {
    const b = await shared(ctx, VEHICLES, 25e3, { timeoutMs: 15e3, headers: { 'Ocp-Apim-Subscription-Key': ctx.secret('NS_API_KEY')! } });
    const d = JSON.parse(b.toString('utf8'));
    ctx.setEntities(treinen(d?.payload?.treinen ?? [], Date.now()));
  },
});
