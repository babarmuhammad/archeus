// One event stream per browser (ADR-0009, p3.5b D1): the tab holding the Web
// Lock is the leader and owns the SSE connection; every other tab hears the
// frames over a BroadcastChannel. When the leader goes, the next tab in the
// lock's queue takes over. Frames carry identities only: a subscriber
// re-queries what it shows, it never reads state out of a frame.
//
// P16 adds the connection's own signals as synthetic frames (§13.1): the
// stream opened, it was lost, and a heartbeat — so every tab, leader or not,
// knows whether what it shows is current.
import { paths, STREAM_PATH } from './generated.ts';

export interface Frame {
  id?: string; // decimal digits as sent: Number() would round ids above 2^53
  event: string;
  data?: unknown;
}

const LOCK = 'archeus-stream';
const CHANNEL = 'archeus-events';

/** Frames synthesised here, never sent by Core. */
export const RESYNC = 'resync'; // re-query everything
export const UNAUTHENTICATED = 'unauthenticated';
export const OPENED = 'stream-open';
export const LOST = 'stream-lost';
export const HEARTBEAT = 'heartbeat';
const HELLO = 'hello';

// p15 §13.4: a heartbeat within 30 s keeps the stream current; silence longer is a dead stream
const FRESH_MS = 30000;

// a block with no blank line never ends: past this the stream is cut, not buffered until the idle timer
const MAX_BUF = 1 << 20;

// a block whose data is not JSON: its id still counts for the reconnect, nothing is emitted
const DROPPED = 'dropped';

function parse(block: string): Frame | null {
  const f: Frame = { event: 'message' };
  let seen = false;
  let comment = false;
  const data: string[] = [];
  for (const line of block.split('\n')) {
    if (!line) continue;
    if (line.startsWith(':')) {
      comment = true;
      continue;
    }
    const i = line.indexOf(': ');
    const k = i < 0 ? line : line.slice(0, i);
    const v = i < 0 ? '' : line.slice(i + 2);
    seen = true;
    if (k === 'id') {
      if (/^\d{1,18}$/.test(v)) f.id = v;
    }
    else if (k === 'event') f.event = v;
    else if (k === 'data') data.push(v); // SSE: the data lines of one event are joined with newlines
  }
  if (data.length) {
    try {
      f.data = JSON.parse(data.join('\n'));
    } catch {
      return { event: DROPPED, id: f.id };
    }
  }
  return seen ? f : comment ? { event: HEARTBEAT } : null;
}

// emit returns false to end the stream here (the caller reconnects)
async function read(body: ReadableStream<Uint8Array>, emit: (f: Frame) => boolean) {
  const reader = body.getReader();
  const text = new TextDecoder();
  let buf = '';
  let idle: ReturnType<typeof setTimeout> | undefined;
  const arm = () => {
    clearTimeout(idle);
    idle = setTimeout(() => void reader.cancel().catch(() => undefined), FRESH_MS);
  };
  arm();
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return;
      buf += text.decode(value, { stream: true });
      let cut: number;
      while ((cut = buf.indexOf('\n\n')) >= 0) {
        const f = parse(buf.slice(0, cut));
        buf = buf.slice(cut + 2);
        if (!f) continue;
        arm();
        if (!emit(f)) {
          await reader.cancel();
          return;
        }
      }
      if (buf.length > MAX_BUF) {
        await reader.cancel();
        return;
      }
    }
  } finally {
    clearTimeout(idle);
  }
}

const sleep = (ms: number, stop: AbortSignal) =>
  new Promise<void>((r) => {
    if (stop.aborted) return r();
    const done = () => {
      clearTimeout(t);
      stop.removeEventListener('abort', done);
      r();
    };
    const t = setTimeout(done, ms);
    stop.addEventListener('abort', done, { once: true });
  });

async function lead(token: string, emit: (f: Frame) => void, stop: AbortSignal) {
  let last: string | undefined;
  let resync = true; // a new leader, a 410 or cursor_expired: re-read everything once the stream is open
  let delay = 250;
  while (!stop.aborted) {
    try {
      const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
      if (last === undefined) {
        // p15 §13.3: anchor on the head first, so a commit made before the stream opens is replayed, not lost
        const a = await fetch(paths.sync(), { headers, signal: stop, cache: 'no-store' });
        if (a.status === 401) {
          emit({ event: UNAUTHENTICATED });
          return;
        }
        if (!a.ok) throw new Error(`sync ${a.status}`);
        last = String(((await a.json()) as { head_seq: number }).head_seq);
      }
      headers['Last-Event-ID'] = last;
      const r = await fetch(STREAM_PATH, { headers, signal: stop, cache: 'no-store' });
      if (r.status === 401) {
        emit({ event: UNAUTHENTICATED });
        return;
      }
      if (r.status === 410) {
        last = undefined; // the cursor is gone: anchor again, then re-read once live
        resync = true;
      } else if (r.ok && r.body) {
        emit({ event: OPENED });
        if (resync) {
          resync = false;
          emit({ event: RESYNC });
        }
        await read(r.body, (f) => {
          if (f.event === DROPPED) {
            if (f.id !== undefined) last = f.id;
            return true;
          }
          delay = 250; // only a delivered frame proves the stream works
          if (f.event === 'cursor_expired') {
            last = undefined;
            resync = true;
            return false;
          }
          if (f.event !== 'shutdown') {
            if (f.id !== undefined) last = f.id;
            emit(f);
          }
          return true;
        });
      }
    } catch {
      if (stop.aborted) return;
    }
    emit({ event: LOST });
    await sleep(delay, stop);
    delay = Math.min(delay * 2, 8000);
  }
}

/** A frame id as an exact seq, or null: Number() also takes '', ' 12 ', '0x10' and '1e5', and rounds ids above 2^53. */
export function seqOf(id: string | undefined): number | null {
  if (id === undefined || !/^(0|[1-9]\d*)$/.test(id)) return null;
  const n = Number(id);
  return Number.isSafeInteger(n) ? n : null;
}

/** Receive every frame, from our own stream or the leader tab's. */
export function subscribe(token: string, onFrame: (f: Frame) => void): () => void {
  const channel = new BroadcastChannel(CHANNEL);
  let open = false; // this tab leads and its stream is open
  channel.onmessage = (m: MessageEvent<Frame>) => {
    // a tab that just arrived asks whether the stream is open (it would
    // otherwise wait for the next heartbeat to know)
    if (m.data.event === HELLO) {
      if (open) channel.postMessage({ event: OPENED });
    } else if (m.data.event !== UNAUTHENTICATED && (m.data.id === undefined || /^\d{1,18}$/.test(m.data.id))) {
      // a refusal is about the leader's credential only; a follower signs out on its own 401.
      // An id is Core's seq (digits, as the leader's parser admits); anything else would set a replay mark to NaN
      onFrame(m.data);
    }
  };
  channel.postMessage({ event: HELLO });
  const stop = new AbortController();
  navigator.locks
    .request(LOCK, { signal: stop.signal }, async () => {
      await lead(token, (f) => {
        if (f.event === OPENED) open = true;
        else if (f.event === LOST || f.event === UNAUTHENTICATED) open = false;
        try {
          onFrame(f);
        } catch (e) {
          reportError(e); // a throwing consumer must not end the reconnect loop
        }
        channel.postMessage(f);
      }, stop.signal);
    })
    .catch(() => undefined);
  return () => {
    stop.abort();
    channel.close();
  };
}
