import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { CITY_DIR } from '../../../server/src/core/load.ts';

/** The municipalities in the frame, as the data layer names them (cities/<CITY>/static/stats/buurten.json, made by cbs.py).
 *  Read on each call, so a bake that runs while the server is up is picked up without a restart. */
export function gemeenten(): string[] {
  try { return [...new Set((JSON.parse(readFileSync(join(CITY_DIR, 'static/stats/buurten.json'), 'utf8')).zones as any[]).map((z) => String(z[2])).filter(Boolean))]; } catch { return []; }
}

/** The middle of a WKT geometry (POINT, LINESTRING, POLYGON or MULTI…): the mean of its corners, enough to put a pin on. */
export function wktMiddle(wkt: string): { lat: number; lon: number } | undefined {
  const n = [...wkt.matchAll(/(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)/g)].map((m) => [+m[1], +m[2]]);
  if (!n.length) return undefined;
  const lon = n.reduce((a, p) => a + p[0], 0) / n.length, lat = n.reduce((a, p) => a + p[1], 0) / n.length;
  return Number.isFinite(lat) && Number.isFinite(lon) ? { lat, lon } : undefined;
}
