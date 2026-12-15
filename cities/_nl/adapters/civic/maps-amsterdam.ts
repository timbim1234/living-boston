import { readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { defineAdapter, localDate, localTime, type AdapterContext } from '../../../../server/src/core/adapter.ts';
import { CITY_DIR } from '../../../../server/src/core/load.ts';
import type { CityEvent, Entity } from '../../../../shared/model.ts';

/**
 * Maps Data van de Gemeente Amsterdam (maps.amsterdam.nl/open_geodata), gebakken door cities/_nl/bake/maps_amsterdam.py in
 * cities/<stad>/static/stats/amsterdam.json:
 *   - de woningbouwplannen die nog lopen (Monitor Woningbouwplannen), in de laag Bouwplannen en vergunningen;
 *   - de werken van het Uitvoeringsprogramma Stadsregie die nu bezig zijn, in Werk aan de weg;
 *   - de markten die vandaag open zijn, met hun tijden, in Buurtactiviteiten en markten;
 *   - de ruimtes voor kunst en cultuur en de buurtvoorzieningen (buurtkamers, huizen van de wijk) als zalen;
 *   - de kunst aan gebouwen (Wandkunst) als kunst in de openbare ruimte.
 * Een stad zonder Amsterdam in het kader heeft het bestand niet; daar staat deze adapter stil.
 */
const SRC = 'maps-amsterdam';
const FILE = join(CITY_DIR, 'static/stats/amsterdam.json');
type Plan = [string, string, number | null, number, number, number, number, number, number];
type Work = [string, string, string, number, number, number, number, string, number, number];
type Market = [string, string, string[], number, number];
interface Data { plans: Plan[]; works: Work[]; markets: Market[]; culture: [string, string, string, string, number, number][]; facilities: [string, string, string, number, number][]; wallart: [string, string, number | null, string, string, number, number][] }

let cache: { mtime: number; d: Data } | null = null;
const load = (): Data | null => { try { const m = statSync(FILE).mtimeMs; if (cache?.mtime !== m) cache = { mtime: m, d: JSON.parse(readFileSync(FILE, 'utf8')) }; return cache.d; } catch { return null; } };

/** The markets of the register, for other adapters that would otherwise show the same market twice. */
export function amsterdamMarkets(): [number, number][] { return (load()?.markets ?? []).map((m) => [m[3], m[4]]); }

/** "9.00-18.00 uur" -> ['09:00', '18:00'] */
export function hours(s: string): [string, string] | undefined {
  const m = s.match(/(\d{1,2})[.:](\d\d)\s*-\s*(\d{1,2})[.:](\d\d)/); if (!m) return undefined;
  const p = (h: string, mm: string) => `${h.padStart(2, '0')}:${mm}`; return [p(m[1], m[2]), p(m[3], m[4])];
}
/** The first day of a quarter, and the last. */
const quarter = (y: number, q: number, end = false) => end ? Date.UTC(y, Math.min(4, Math.max(1, q)) * 3, 0, 23) : Date.UTC(y, (Math.min(4, Math.max(1, q)) - 1) * 3, 1);
const n = (v: number) => v.toLocaleString('nl-NL');

export default defineAdapter({
  id: SRC,
  intervalMs: 30 * 60e3,
  async poll(ctx: AdapterContext) {
    const d = load(); if (!d) return;
    const t = statSync(FILE).mtimeMs, now = Date.now(), ents: Entity[] = [], evs: CityEvent[] = [];
    d.culture.forEach(([name, disc, room, about, lat, lon], i) => ents.push({ id: `${SRC}:c${i}`, kind: 'venue', source: SRC, label: name, lat, lon, t, basis: 'observed',
      props: { kind: [disc, room.toLowerCase()].filter(Boolean).join(', ') || undefined, about: about || undefined } }));
    d.facilities.forEach(([name, cat, addr, lat, lon], i) => ents.push({ id: `${SRC}:f${i}`, kind: 'venue', source: SRC, label: name, lat, lon, t, basis: 'observed',
      props: { kind: cat.toLowerCase() || undefined, address: addr || undefined } }));
    d.wallart.forEach(([title, artist, year, tech, addr, lat, lon], i) => ents.push({ id: `${SRC}:w${i}`, kind: 'art', source: SRC, label: title, lat, lon, t, basis: 'observed',
      props: { artist: artist || undefined, year: year ?? undefined, type: tech || undefined, address: addr || undefined } }));
    ctx.setEntities(ents);

    for (const [i, [name, phase, start, total, social, mid, high, lat, lon]] of d.plans.entries()) {
      const begin = start ? Date.UTC(start, 0, 1) : t, mix = [social && `${n(social)} sociale huur`, mid && `${n(mid)} middenhuur`, high && `${n(high)} duur`].filter(Boolean).join(', ');
      evs.push({ id: `${SRC}:p${i}`, kind: 'development', source: SRC, title: `Woningbouw: ${name}`, lat, lon, t, start: begin, severity: 0, basis: 'scheduled',
        detail: [phase, total ? `${n(total)} woningen${mix ? ` (${mix})` : ''}` : '', start ? `start bouw ${start}` : ''].filter(Boolean).join(' · '),
        props: { fase: phase, woningen: total, sociaal: social, midden: mid, duur: high, startBouw: start } });
    }
    for (const [i, [name, org, about, y0, q0, y1, q1, nuisance, lat, lon]] of d.works.entries()) {
      if (!y0 || !y1) continue; const start = quarter(y0, q0), end = quarter(y1, q1, true);
      if (now < start || now > end) continue;
      evs.push({ id: `${SRC}:w${i}`, kind: 'construction', source: SRC, title: name, lat, lon, t, start, end, expires: end, basis: 'scheduled',
        severity: 0,
        detail: [about, org && `Opdracht: ${org}`, `Q${q0} ${y0} t/m Q${q1} ${y1}`, nuisance && `hinder: ${nuisance.toLowerCase()}`].filter(Boolean).join(' · '),
        props: { opdrachtgever: org, hinder: nuisance || undefined } });
    }
    const date = localDate(), day = (new Date(date + 'T12:00:00Z').getUTCDay() + 6) % 7;
    d.markets.forEach(([place, goods, week, lat, lon], i) => {
      const h = hours(week[day] ?? ''); if (!h) return;
      const start = localTime(`${date} ${h[0]}`)!, end = localTime(`${date} ${h[1]}`)!;
      evs.push({ id: `${SRC}:m${i}:${date}`, kind: 'market', source: SRC, title: `Markt ${place}`, detail: `${goods ? goods + ' · ' : ''}vandaag ${h[0]}–${h[1]}`, lat, lon,
        t: start, start, end, expires: end, severity: 0, basis: 'scheduled', props: { artikelen: goods } });
    });
    ctx.setEvents(evs);
  },
});
