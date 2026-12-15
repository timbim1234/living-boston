import { readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { defineAdapter, localDate, localTime, type AdapterContext } from '../../../../server/src/core/adapter.ts';
import { CITY_DIR } from '../../../../server/src/core/load.ts';
import type { CityEvent, Entity } from '../../../../shared/model.ts';
import { amsterdamMarkets } from '../civic/maps-amsterdam.ts';

/**
 * Het stadsleven uit OpenStreetMap: zalen en podia (theaters, bioscopen, poppodia, musea, stadions, buurthuizen), kunst in
 * de openbare ruimte, trein-, metro- en sneltramstations, en de markten die vandaag open zijn volgens hun openingstijden. Gebakken door cities/_nl/bake/plekken.py
 * in cities/<stad>/static/stats/plekken.json; deze adapter leest dat bestand en zet de markten van vandaag in de stad.
 */
const FILE = join(CITY_DIR, 'static/stats/plekken.json');
type Plekken = { venues: [string, string, number, number, number | null][]; art: [string, string, string, number, number][]; markets: [string, string, number, number][]; stations?: [string, string, number, number][] };
/** the pin colour of a station by what stops there */
const STATION: Record<string, [string, string]> = { trein: ['Treinstation', '#f2b200'], metro: ['Metrostation', '#3a6fb0'], sneltram: ['Sneltramhalte', '#7a5fb0'] };
const DAYS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'];

/** Today's opening times in an OSM opening_hours value, for the plain forms ("Mo-Sa 09:00-17:00; Su off"). Rules with
 *  months, weeks of the month or holidays are skipped: a market they describe is left out rather than shown on the wrong day. */
export function openToday(oh: string, day: number): [string, string] | undefined {
  let hit: [string, string] | undefined;
  for (const raw of oh.split(';')) {
    const r = raw.trim();
    if (!r || /\[|PH|SH|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|week/i.test(r)) continue;
    const m = r.match(/^((?:Mo|Tu|We|Th|Fr|Sa|Su)(?:\s*-\s*(?:Mo|Tu|We|Th|Fr|Sa|Su))?(?:\s*,\s*(?:Mo|Tu|We|Th|Fr|Sa|Su)(?:\s*-\s*(?:Mo|Tu|We|Th|Fr|Sa|Su))?)*)\s+(off|closed|(\d\d:\d\d)-(\d\d:\d\d))/);
    if (!m) continue;
    const on = m[1].split(',').some((part) => { const [a, b = a] = part.split('-').map((s) => DAYS.indexOf(s.trim())); return a <= b ? day >= a && day <= b : day >= a || day <= b; });
    if (on) hit = m[3] ? [m[3], m[4]] : undefined;
  }
  return hit;
}
/** today's weekday (0 = Monday) and date in the city */
const today = () => { const date = localDate(), day = (new Date(date + 'T12:00:00Z').getUTCDay() + 6) % 7; return { day, date }; };

let cache: { mtime: number; d: Plekken } | null = null;
const load = (): Plekken | null => { try { const m = statSync(FILE).mtimeMs; if (cache?.mtime !== m) cache = { mtime: m, d: JSON.parse(readFileSync(FILE, 'utf8')) }; return cache.d; } catch { return null; } };

export default defineAdapter({
  id: 'openstreetmap-plekken',
  intervalMs: 30 * 60e3,
  async poll(ctx: AdapterContext) {
    const d = load(); if (!d) throw new Error('plekken.json ontbreekt: bak hem met cities/_nl/bake/plekken.py');
    const t = statSync(FILE).mtimeMs, ents: Entity[] = [];
    d.venues.forEach(([name, kind, lat, lon, capacity], i) => ents.push({ id: `openstreetmap-plekken:v${i}`, kind: 'venue', source: 'openstreetmap-plekken', label: name, lat, lon, t, basis: 'observed', props: { kind, capacity: capacity ?? undefined } }));
    d.art.forEach(([name, artist, type, lat, lon], i) => ents.push({ id: `openstreetmap-plekken:a${i}`, kind: 'art', source: 'openstreetmap-plekken', label: name || 'Kunstwerk', lat, lon, t, basis: 'observed', props: { artist: artist || undefined, type: type || undefined } }));
    (d.stations ?? []).forEach(([name, kind, lat, lon], i) => ents.push({ id: `openstreetmap-plekken:s${i}`, kind: 'station', source: 'openstreetmap-plekken', label: name, lat, lon, t, basis: 'observed', props: { soort: STATION[kind]?.[0] ?? 'Station', color: STATION[kind]?.[1] } }));
    ctx.setEntities(ents);
    // a market the municipal register has too comes from there (maps-amsterdam), with its own hours
    const { day, date } = today(), evs: CityEvent[] = [], reg = amsterdamMarkets(), near = (lat: number, lon: number) => reg.some(([a, b]) => Math.abs(a - lat) < 0.003 && Math.abs(b - lon) < 0.005);
    d.markets.forEach(([name, oh, lat, lon], i) => {
      if (near(lat, lon)) return;
      const h = oh && openToday(oh, day); if (!h) return;
      const start = localTime(`${date} ${h[0]}`)!, end = localTime(`${date} ${h[1]}`)!;
      evs.push({ id: `openstreetmap-plekken:m${i}:${date}`, kind: 'market', source: 'openstreetmap-plekken', title: name, detail: `Vandaag ${h[0]}–${h[1]}`, lat, lon, t: start, start, end, severity: 0, basis: 'scheduled', expires: end, props: { openingHours: oh } });
    });
    ctx.setEvents(evs);
  },
});
