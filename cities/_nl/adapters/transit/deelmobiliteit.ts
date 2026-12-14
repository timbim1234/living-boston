// After Living Eindhoven (github.com/jdungen/living-eindhoven), MIT License: the copyright notice is in cities/aalsmeer/README.md.
import { defineAdapter, ts } from '../../../../server/src/core/adapter.ts';
import { inBounds, type Entity } from '../../../../shared/model.ts';

/**
 * Deelfietsen en deelscooters die in de openbare ruimte geparkeerd staan, uit het Dashboard Deelmobiliteit (CROW, met
 * meer dan 30 overheden), waarvan de open API de GBFS- en MDS-feeds van alle aanbieders in Nederland samenbrengt
 * (docs.dashboarddeelmobiliteit.nl/api_docs/available_vehicles).
 *
 * De API heeft geen parameters en geeft elk beschikbaar voertuig in het land (ongeveer 5 MB), dus hij wordt elke 10
 * minuten gelezen en hier tot het kader teruggebracht. Voertuigen worden per vak van ongeveer 250 m geteld in plaats van
 * los getoond: een geparkeerde fiets beweegt niet, en de tellingen blijven op stadsschaal leesbaar.
 * Deelauto's blijven weg: daar horen ook auto's van particulieren bij, die bij iemands huis staan.
 * De voertuig-id's in deze API worden na elke rit opnieuw gemaakt, zeggen dus niets over een gebruiker, en worden niet bewaard.
 */
const ID = 'deelmobiliteit', FEED = 'https://api.datadeelmobiliteit.nl/vehicles';
const D_LAT = 0.00225, D_LON = 0.0037;   // ongeveer 250 bij 250 m op deze breedte
const OPERATOR: Record<string, string> = { dott: 'Dott', felyx: 'Felyx', check: 'Check', donkey: 'Donkey Republic', cykl: 'Cykl', baqme: 'BAQME', gosharing: 'GO Sharing', cooltra: 'Cooltra', bolt: 'Bolt', lime: 'Lime', tier: 'TIER', hely: 'Hely', mywheels: 'MyWheels', uwdeelfiets: 'UWdeelfiets' };
const name = (s: string) => OPERATOR[s] ?? s.replace(/[_-]/g, ' ').replace(/^\w/, (c) => c.toUpperCase());
const BIKE = new Set(['bicycle', 'cargo_bicycle']), SCOOTER = new Set(['moped', 'scooter', 'scooter_standing', 'scooter_seated']);

export function cells(vehicles: any[], t: number): Entity[] {
  const by = new Map<string, { lat: number; lon: number; bikes: number; ebikes: number; cargo: number; scooters: number; ops: Set<string> }>();
  for (const v of vehicles) {
    const ff = String(v.form_factor ?? ''), lat = +v.lat, lon = +v.lon;
    if (v.is_disabled || v.is_reserved || (!BIKE.has(ff) && !SCOOTER.has(ff)) || !Number.isFinite(lat) || !inBounds(lat, lon)) continue;
    const k = `${Math.floor(lat / D_LAT)}_${Math.floor(lon / D_LON)}`, c = by.get(k) ?? { lat: 0, lon: 0, bikes: 0, ebikes: 0, cargo: 0, scooters: 0, ops: new Set<string>() };
    const n = c.bikes + c.scooters; c.lat = (c.lat * n + lat) / (n + 1); c.lon = (c.lon * n + lon) / (n + 1);
    if (BIKE.has(ff)) { c.bikes++; if (v.propulsion_type && v.propulsion_type !== 'human') c.ebikes++; if (ff === 'cargo_bicycle') c.cargo++; } else c.scooters++;
    c.ops.add(name(String(v.system_id ?? ''))); by.set(k, c);
  }
  return [...by].map(([k, c]): Entity => {
    const parts = [c.bikes && `${c.bikes} ${c.bikes === 1 ? 'deelfiets' : 'deelfietsen'}`, c.scooters && `${c.scooters} ${c.scooters === 1 ? 'deelscooter' : 'deelscooters'}`].filter(Boolean).join(', ');
    return {
      id: `${ID}:${k}`, kind: 'bikeshare', source: ID, label: parts.replace(/^./, (x) => x.toUpperCase()), lat: +c.lat.toFixed(5), lon: +c.lon.toFixed(5), t, basis: 'observed', expires: t + 30 * 60e3,
      // the engine's bike share card reads bikes, ebikes and status
      props: { bikes: c.bikes, ebikes: c.ebikes || undefined, status: [c.scooters ? `${c.scooters} ${c.scooters === 1 ? 'scooter' : 'scooters'}` : '', c.cargo ? `${c.cargo} bakfiets${c.cargo === 1 ? '' : 'en'}` : '', [...c.ops].sort().join(', ')].filter(Boolean).join(' · '), capacity: c.bikes + c.scooters },
    };
  });
}

export default defineAdapter({
  id: ID,
  intervalMs: 10 * 60e3,
  staleAfterMs: 60 * 60e3,
  async poll(ctx) {
    const d = await ctx.json(FEED, { timeoutMs: 60e3, maxBytes: 25e6 });
    const out = cells(d.data?.vehicles ?? [], ts(d.last_updated) ?? Date.now());
    if (!out.length) throw new Error('geen deelfietsen of deelscooters in het kader');
    ctx.setEntities(out);
  },
});
