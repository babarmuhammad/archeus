// How the SPA reaches Core: its device token (IndexedDB), the fetch wrapper the
// generated client sends through, and the two bootstraps — a launch code
// (p3.5b D7) on this machine, a pairing code (P15 §6) anywhere. The token only
// ever travels in the Authorization header — never in a URL.
import { api, type Send } from './generated.ts';
import { seqOf } from './stream.ts';
import { clearSnapshot } from '../data/snapshot.ts';
import { newKey } from '../data/commands.ts';

const DB = 'archeus';
const STORE = 'auth';
const KEY = 'device-token';

export class CoreError extends Error {
  readonly status: number;
  readonly code: string;
  readonly detail: Record<string, unknown>;
  constructor(status: number, code: string, detail: Record<string, unknown>) {
    super(`${status} ${code}`);
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

function store<T>(mode: IDBTransactionMode, op: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open(DB, 1);
    open.onupgradeneeded = () => open.result.createObjectStore(STORE);
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const db = open.result;
      try {
        const tx = db.transaction(STORE, mode);
        const req = op(tx.objectStore(STORE));
        let out: T;
        req.onsuccess = () => (out = req.result);
        req.onerror = () => reject(req.error);
        // a write is saved when its transaction commits, not when the request succeeds
        tx.oncomplete = () => (db.close(), resolve(out));
        tx.onabort = () => (db.close(), reject(tx.error));
      } catch (e) {
        // a throw here fires inside onsuccess: nothing else would close db or settle the promise
        db.close();
        reject(e);
      }
    };
  });
}

// The Qt shell's page (`memory=1`, T-096) keeps its token here and never on disk
// (p20 D1); the flag itself is no secret, and a reload keeps it in the tab.
const MEMORY = 'archeus-token-in-memory';
let held: string | undefined;
export const memoryOnly = () => typeof sessionStorage !== 'undefined' && sessionStorage.getItem(MEMORY) === '1';

const loadToken = () => (memoryOnly() ? Promise.resolve(held) : store<string | undefined>('readonly', (s) => s.get(KEY)));
const saveToken = (t: string) => (memoryOnly() ? Promise.resolve((held = t)) : store('readwrite', (s) => s.put(t, KEY)));
// In memory mode the disk copy is retire()'s alone: a live one it kept must be
// revoked before it goes, never deleted on the side (T-096 review finding 2).
export const clearToken = () => {
  held = undefined;
  return memoryOnly() ? Promise.resolve() : store('readwrite', (s) => s.delete(KEY));
};

/** A token an earlier shell kept on disk (T-096): revoked through itself before
 * it is deleted, because deleted but live it would still be an admin token in
 * the profile - LevelDB keeps a deleted value's bytes until it compacts, and no
 * page can make it, so what stays is a dead token. Core down or refusing: it
 * stays where it is and the next launch tries again. */
async function retire(old: string) {
  const send = sender(old);
  try {
    await api.revokeDevice(send, (await api.sync(send)).client.id, { idempotency_key: newKey() });
  } catch (e) {
    if (!(e instanceof CoreError && e.status === 401)) return; // 401: already dead
  }
  await store('readwrite', (s) => s.delete(KEY));
}

const READ_TIMEOUT_MS = 30_000;

/** `onSeq` hears the `X-Archeus-Seq` Core sent with a read (P15 §13): the event
 * head the answer was read at. */
export function sender(token?: string, onSeq?: (path: string, seq: number) => void): Send {
  return async <T>(method: string, path: string, body?: unknown): Promise<T> => {
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    let r: Response;
    // a POST may have reached Core before the connection failed: marked answered (the TUI does the same)
    const maybeApplied = method === 'POST' ? { answered: true } : {};
    // a read with no answer (a gateway can hold the connection open for ever) aborts; the timer
    // covers the body too and is cleared once it is read; writes keep none (their outcome is unknown)
    const ctl = new AbortController();
    const timer = method === 'GET' ? setTimeout(() => ctl.abort(), READ_TIMEOUT_MS) : undefined;
    try {
      r = await fetch(path, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: ctl.signal,
      });
    } catch {
      clearTimeout(timer);
      throw new CoreError(0, 'network', maybeApplied);
    }
    const data = await r.json().catch(() => undefined);
    clearTimeout(timer);
    // a body that never arrived whole (the connection dropped mid-read) is no
    // answer: never data, which a read would show and the snapshot would keep.
    // A POST answered 5xx without JSON (a proxy's HTML 502/504) may have reached
    // Core: an unknown outcome, so the retry reuses the key (fyq712)
    if (data === undefined || data === null) {
      if (r.ok || (method === 'POST' && r.status >= 500)) throw new CoreError(0, 'network', maybeApplied);
      throw new CoreError(r.status, 'invalid_response', {});
    }
    if (!r.ok) throw new CoreError(r.status, data.error, data.detail ?? {});
    // after the body and a good status: an error answer must not move the caller's sequence
    const seq = seqOf(r.headers.get('X-Archeus-Seq') ?? undefined);
    if (seq !== null && onSeq) onSeq(path, seq);
    return data as T;
  };
}

export interface Grant {
  token: string;
  scopes: string[];
}

/** The fragment's bootstrap, read and removed at once. */
export function takeFragment(): { launch?: string; pair?: string } {
  const p = new URLSearchParams(location.hash.slice(1));
  const out = { launch: p.get('launch') ?? undefined, pair: p.get('pair') ?? undefined };
  if (p.get('memory') === '1') sessionStorage.setItem(MEMORY, '1');
  if (out.launch || out.pair || p.has('memory')) history.replaceState(null, '', location.pathname + location.search);
  return out;
}

/** The device token to use, or null when there is none and no launch code.
 * The stored token is tried first; a launch code is redeemed only when there
 * is no token or Core refused it. */
export async function authenticate(launch?: string): Promise<string | null> {
  if (memoryOnly()) {
    const old = await store<string | undefined>('readonly', (s) => s.get(KEY));
    if (old) await retire(old);
    // no launch code: Core down is still the offline snapshot (P19 B7), whose
    // cue is the error a read with no token meets
    if (!launch) await api.version(sender()).catch((e) => {
      if (!(e instanceof CoreError && e.status === 401)) throw e;
    });
  }
  const stored = await loadToken();
  if (stored) {
    try {
      await api.version(sender(stored));
      return stored;
    } catch (e) {
      if (!(e instanceof CoreError && e.status === 401)) throw e;
      // revoked while away: the revocation is read before anything is shown
      await clearToken();
      await clearSnapshot();
    }
  }
  if (!launch) return null;
  try {
    return await keep(await api.launchRedeem(sender(), { code: launch, platform: 'web' }));
  } catch (e) {
    if (e instanceof CoreError && e.status === 401) return null;
    throw e;
  }
}

/** Save a redeemed token. If no client can hold it, Core's device is revoked through itself. */
async function keep(out: { token: string; device_id: string }): Promise<string> {
  try {
    await saveToken(out.token);
  } catch (e) {
    await api.revokeDevice(sender(out.token), out.device_id, { idempotency_key: newKey() }).catch(() => undefined);
    throw e;
  }
  return out.token;
}

/** Redeem a pairing code (P15 §6.1 step 3): the new token replaces any stored one. */
export async function redeemPairing(code: string, name: string, pin?: string): Promise<string> {
  const platform = /android/i.test(navigator.userAgent)
    ? 'android'
    : /iphone|ipad/i.test(navigator.userAgent)
      ? 'ios'
      : 'web';
  return keep(await api.pairRedeem(sender(), { code, platform, name: name || null, pin: pin || null }));
}
