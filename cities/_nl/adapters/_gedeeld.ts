import { mkdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { AdapterContext, FetchOpts } from '../../../server/src/core/adapter.ts';

/**
 * Eén download voor alle steden op deze machine. Landelijke bestanden (NDW, OVapi) zijn voor elke stad dezelfde; draaien
 * er meer steden naast elkaar (het stedenmenu), dan haalt de eerste het bestand op en lezen de andere het van schijf, zolang
 * het jonger is dan `fresh`. Zo stuurt de bron geen 429 terug omdat vier processen tegelijk hetzelfde vragen.
 * Een download die al loopt (een lock-bestand ernaast) wordt afgewacht in plaats van nog eens gestart, en een download
 * die net mislukte (een 429, een time-out) wordt tien minuten door geen enkel proces opnieuw geprobeerd.
 * De map staat in de tijdelijke map van het systeem; zonder schrijfrecht werkt alles gewoon, maar zonder delen.
 */
const age = (f: string) => { try { return Date.now() - statSync(f).mtimeMs; } catch { return Infinity; } };
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const SHARED = join(tmpdir(), 'open-data-cache');
export async function shared(ctx: AdapterContext, url: string, fresh: number, opts: FetchOpts = {}): Promise<Buffer> {
  const at = join(SHARED, url.replace(/^https?:\/\//, '').replace(/[^\w.-]+/g, '_'));
  const lock = at + '.lock', failed = at + '.failed', wait = opts.timeoutMs ?? 20e3;
  const gaveUp = () => { if (age(failed) < Math.min(fresh, 10 * 60e3)) throw new Error('gedeelde download mislukte net: ' + readFileSync(failed, 'utf8').slice(0, 160)); };
  gaveUp();
  // een ander proces haalt hem al op: wacht tot het bestand er is, of tot die download te lang duurt
  while (age(at) >= fresh && age(lock) < wait && !ctx.signal.aborted) await sleep(2000);
  gaveUp();
  try { if (age(at) < fresh) return readFileSync(at); } catch { /* nog niet opgehaald */ }
  try { mkdirSync(SHARED, { recursive: true }); writeFileSync(lock, String(process.pid)); } catch { /* zonder lock */ }
  try {
    const b = await ctx.buffer(url, opts);
    try { const tmp = `${at}.${process.pid}`; writeFileSync(tmp, b); renameSync(tmp, at); rmSync(failed, { force: true }); } catch { /* delen is een gemak */ }
    return b;
  } catch (e) {
    try { writeFileSync(failed, String((e as Error)?.message ?? e)); } catch { /* geen schrijfrecht */ }
    throw e;
  } finally { try { rmSync(lock, { force: true }); } catch { /* al weg */ } }
}
