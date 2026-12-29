// Screen-reader announcements (p16-design-gate §17): one polite region,
// rate-limited to one announcement per 5 s (what needs the person first, else the latest wins), and one
// assertive announcement per new approval. Nothing is announced per stream
// frame. The limiter is pure; the DOM writer is below it.

export const POLITE_EVERY_MS = 5000;

export interface Limiter {
  /** the text to announce now, or null when it must wait: held until `flush`, one
   * *first* text (it needs the person, Q478) and the latest of the others */
  offer(text: string, now: number, first?: boolean): string | null;
  flush(now: number): string | null;
  waiting(): boolean;
}

export function limiter(every = POLITE_EVERY_MS): Limiter {
  let last = -Infinity;
  let needs: string | null = null;
  let pending: string | null = null;
  const flush = (now: number) => {
    if (now - last < every) return null;
    const t = needs ?? pending;
    if (needs !== null) needs = null;
    else pending = null;
    if (t !== null) last = now;
    return t;
  };
  return {
    offer(text, now, first = false) {
      if (!text) return null; // nothing to say must not spend the slot or drop the pending text
      if (first) needs = text;
      else pending = text;
      return flush(now);
    },
    flush,
    waiting: () => needs !== null || pending !== null,
  };
}

const polite = limiter();
const announcedApprovals = new Set<string>();
let timer: ReturnType<typeof setTimeout> | undefined;

function write(id: string, text: string) {
  const el = typeof document === 'undefined' ? null : document.getElementById(id);
  if (!el) return;
  el.textContent = '';
  setTimeout(() => (el.textContent = text), 30);
}

export function announce(text: string, first = false) {
  const t = polite.offer(text, Date.now(), first);
  if (t) write('live-polite', t);
  later();
}

function later() {
  clearTimeout(timer);
  if (!polite.waiting()) return;
  timer = setTimeout(() => {
    const t = polite.flush(Date.now());
    if (t) write('live-polite', t);
    later();
  }, POLITE_EVERY_MS);
}

// assertive texts go one at a time: each stays 30 ms before the next clear
const assertiveQueue: string[] = [];
let assertiveBusy = false;
function drainAssertive() {
  const text = assertiveQueue.shift();
  if (text === undefined) {
    assertiveBusy = false;
    return;
  }
  assertiveBusy = true;
  const el = typeof document === 'undefined' ? null : document.getElementById('live-assertive');
  if (el) el.textContent = '';
  setTimeout(() => {
    if (el) el.textContent = text;
    setTimeout(drainAssertive, 30);
  }, 30);
}

/** Once per approval id, assertively. */
export function announceApproval(id: string, text: string) {
  if (announcedApprovals.has(id)) return;
  announcedApprovals.add(id);
  assertiveQueue.push(text);
  if (!assertiveBusy) drainAssertive();
}
