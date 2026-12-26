// The read cache (p16-design-gate §14.1, D8): one entry per read path, fetched
// when a component first shows it, re-read only when a stream frame makes it
// stale (invalidation.ts) or the connection resyncs. It holds Core's answers
// and nothing else — no optimistic write, no derived state.
import { useCallback, useEffect, useRef, useSyncExternalStore } from 'react';
import { paths, type Send } from '../api/generated.ts';
import { CoreError } from '../api/transport.ts';
import { initial, next, type ConnState, type Signal } from './connection.ts';

export interface Frame {
  id?: string; // Core's event seq (the SSE id, decimal digits): the event's own time
  event: string;
  data?: unknown;
}

export interface Snapshot<T> {
  data?: T;
  error?: CoreError;
  pending: boolean;
  gen: number; // the connection generation it was read in
  seq?: number; // the event head Core read it at (X-Archeus-Seq)
}

interface Entry {
  snap: Snapshot<unknown>;
  listeners: Set<() => void>;
  inflight: boolean;
  again: boolean;
}

const EMPTY: Snapshot<never> = { pending: true, gen: -1 };

class Store {
  private entries = new Map<string, Entry>();
  private send: Send | null = null;
  private stale: ((path: string) => boolean)[] = [];
  private timer: ReturnType<typeof setTimeout> | undefined;
  private settle: ReturnType<typeof setTimeout> | undefined;
  conn: ConnState = initial();
  private connListeners = new Set<() => void>();
  private frameListeners = new Set<(f: Frame) => void>();
  private readListeners = new Set<(path: string, data: unknown, seq?: number) => void>();
  readonly seqs = new Map<string, number>();

  /** A stream frame arrived (after it invalidated what it makes stale). A
   * listener may only react to the frame's type and subject — never read its
   * payload as state (P14): the graph pulses a live execution's edge (P18 A8). */
  frame(f: Frame) {
    this.frameListeners.forEach((l) => {
      try {
        l(f);
      } catch (e) {
        reportError(e); // one throwing listener must not hide the frame from the rest
      }
    });
  }

  onFrame(l: (f: Frame) => void) {
    this.frameListeners.add(l);
    return () => void this.frameListeners.delete(l);
  }

  /** Hears every successful read (the offline snapshot keeps the Now ones). */
  onRead(l: (path: string, data: unknown, seq?: number) => void) {
    this.readListeners.add(l);
    return () => void this.readListeners.delete(l);
  }

  configure(send: Send) {
    this.send = send;
    // subscribe() reads while send is still null (child effects run before the root's): re-arm those
    for (const [path, e] of this.entries)
      if (e.listeners.size && (e.snap === EMPTY || e.snap.gen < this.conn.gen)) void this.fetch(path);
  }

  // OPENED, then RESYNC from stream.ts with nothing in between: that pair is the first open of a cold start
  private firstOpen = false;

  open() {
    const cold = this.conn.conn === 'connecting';
    this.signal('stream_open');
    this.firstOpen = cold;
  }

  // the first open already re-reads what was read before it (the connecting -> live branch of signal), so its RESYNC
  // is skipped: a second re-read would show "Back" and hold commands for 4 s on a fresh start
  resync() {
    const cold = this.firstOpen;
    this.firstOpen = false;
    if (!cold) this.signal('resync');
  }

  signal(sig: Signal) {
    this.firstOpen = false;
    const before = this.conn;
    this.conn = next(this.conn, sig);
    // a signed-out or revoked client shows no rows it read before (fyq292)
    if (sig === 'unauthorized' || sig === 'self_revoked')
      for (const [path, e] of this.entries) if (e.snap.data !== undefined) this.set(path, { ...e.snap, data: undefined });
    if (this.conn !== before) {
      this.connListeners.forEach((l) => l());
      if (this.conn.gen !== before.gen) this.invalidateAll();
      // a stream opened while connecting goes live at the same generation: reads made before it opened are re-read now, as invalidate() does (fyq712)
      if (sig === 'stream_open' && before.conn === 'connecting')
        for (const [path, e] of this.entries) {
          if (e.listeners.size) void this.fetch(path);
          else if (e.inflight) e.again = true;
          else {
            this.entries.delete(path);
            this.seqs.delete(path);
          }
        }
      if (this.conn.conn === 'resynced') {
        clearTimeout(this.settle); // a second resync restarts the 4 s "Back", never ends it early
        this.settle = setTimeout(() => this.signal('settled'), 4000);
      }
    }
  }

  subscribeConn = (l: () => void) => {
    this.connListeners.add(l);
    return () => this.connListeners.delete(l);
  };

  private entry(path: string): Entry {
    let e = this.entries.get(path);
    if (!e) {
      e = { snap: EMPTY, listeners: new Set(), inflight: false, again: false };
      this.entries.set(path, e);
    }
    return e;
  }

  snapshot(path: string): Snapshot<unknown> {
    return this.entries.get(path)?.snap ?? EMPTY;
  }

  subscribe(path: string, l: () => void) {
    const e = this.entry(path);
    e.listeners.add(l);
    if (e.snap === EMPTY || e.snap.gen < this.conn.gen) void this.fetch(path);
    return () => {
      e.listeners.delete(l);
      // a search is typed, one path per query: keep it only while someone shows it
      if (e.listeners.size === 0 && path.startsWith(paths.searchTitles())) {
        this.entries.delete(path);
        this.seqs.delete(path);
      }
    };
  }

  private set(path: string, snap: Snapshot<unknown>) {
    const e = this.entry(path);
    e.snap = snap;
    e.listeners.forEach((l) => l());
  }

  async fetch(path: string) {
    const e = this.entry(path);
    if (!this.send) return;
    if (e.inflight) {
      e.again = true; // a notice during a fetch collapses into one more fetch
      return;
    }
    e.inflight = true;
    if (!e.snap.pending) this.set(path, { ...e.snap, pending: true });
    try {
      do {
        e.again = false;
        const gen = this.conn.gen;
        try {
          const data = await this.send('GET', path);
          // evicted or replaced while in flight: not ours any more
          if (this.entries.get(path) !== e) return;
          // signed out meanwhile (its 401 cleared the rows): drop the answer, end the pending
          if (this.conn.conn === 'unauthenticated' || this.conn.conn === 'revoked') {
            this.set(path, { ...e.snap, pending: false });
            return;
          }
          this.set(path, { data, pending: false, gen, seq: this.seqs.get(path) });
          // a listener's failure is its own: it must not turn this read into an error
          this.readListeners.forEach((l) => {
            try {
              l(path, data, this.seqs.get(path));
            } catch {
              /* the read stands; the other listeners still hear it */
            }
          });
        } catch (err) {
          const error = err instanceof CoreError ? err : new CoreError(0, 'network', {});
          if (error.status === 401) this.signal('unauthorized');
          if (this.entries.get(path) !== e) return;
          this.set(path, { ...e.snap, error, pending: false, gen });
        }
      } while (e.again && this.conn.conn !== 'unauthenticated' && this.conn.conn !== 'revoked');
    } finally {
      e.inflight = false;
    }
  }

  /** Mark reads stale; those on screen are re-read in one batch per 50 ms. */
  invalidate(pred: (path: string) => boolean) {
    this.stale.push(pred);
    if (this.timer === undefined)
      this.timer = setTimeout(() => {
        const preds = this.stale;
        this.stale = [];
        this.timer = undefined;
        for (const [path, e] of this.entries) {
          if (!preds.some((p) => p(path))) continue;
          if (e.listeners.size) void this.fetch(path);
          else if (e.inflight) e.again = true; // the answer in flight predates this frame: read once more
          else {
            this.entries.delete(path); // read again when next shown
            this.seqs.delete(path);
          }
        }
      }, 50);
  }

  invalidateAll() {
    this.invalidate(() => true);
  }
}

export const store = new Store();

/** The cached answer of GET *path* (null: nothing to read yet). */
export function useRead<T>(path: string | null): Snapshot<T> {
  // stable per path: an inline subscribe is a new one every render, and React would
  // unsubscribe and resubscribe each time (a search entry is refetched on every pass)
  const subscribe = useCallback((l: () => void) => (path ? store.subscribe(path, l) : () => undefined), [path]);
  const snapshot = useCallback(() => (path ? store.snapshot(path) : EMPTY), [path]);
  const snap = useSyncExternalStore(subscribe, snapshot);
  return snap as Snapshot<T>;
}

/** The cached answers of several reads, as one value that changes only when
 * one of them does. */
export function useReads<T>(paths: readonly string[]): Snapshot<T>[] {
  const key = paths.join('\n');
  const last = useRef<Snapshot<unknown>[]>([]);
  const subscribe = useCallback(
    (l: () => void) => {
      const offs = key ? key.split('\n').map((p) => store.subscribe(p, l)) : [];
      return () => offs.forEach((off) => off());
    },
    [key],
  );
  return useSyncExternalStore(subscribe, () => {
    const snaps = key ? key.split('\n').map((p) => store.snapshot(p)) : [];
    const prev = last.current;
    if (snaps.length !== prev.length || snaps.some((s, i) => s !== prev[i])) last.current = snaps;
    return last.current;
  }) as Snapshot<T>[];
}

export function useConn(): ConnState {
  return useSyncExternalStore(store.subscribeConn, () => store.conn);
}

/** Re-read *path* every *ms* while shown — only for a clock-driven value Core
 * computes at read time (an approval's expiry), never instead of the stream. */
export function useRefresh(path: string | null, ms: number) {
  useEffect(() => {
    if (!path) return;
    const t = setInterval(() => void store.fetch(path), ms);
    return () => clearInterval(t);
  }, [path, ms]);
}
