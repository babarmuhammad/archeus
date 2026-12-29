// Sending a command (p16-design-gate §13.3). One idempotency key per USER
// ACTION, reused by every retry of that action, so Core applies it once; no
// command is queued, and nothing is shown as done until a re-read says so.
// What a refusal means is Core's — this only turns its answer into words. Pure
// but for the key generator, which is injectable for tests.

export interface Refusal {
  status: number;
  code: string;
  detail: Record<string, unknown>;
}

// randomUUID exists only in secure contexts (https, localhost); getRandomValues is
// available on the plain-http LAN origins too, so the fallback is still random
export const newKey = () => {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('');
};

/** One unambiguous string for a tuple of ids or names: a view may not call
 * JSON.stringify itself (tests/v1/design: no view renders JSON), and joining
 * with a separator would let two different tuples collide. */
export const tupleKey = (...parts: unknown[]): string => JSON.stringify(parts);

/** An action with its own key: `send` may be called again (a network retry,
 * a `503 busy`) and carries the same key every time. */
export function action<T>(send: (key: string) => Promise<T>, key: string = newKey()) {
  return { key, send: () => send(key) };
}

/** The request body of an approval decision: it echoes the `action_hash` the
 * card displayed (P9 X02), never the approval's id or a recomputed hash. */
export function decideBody(
  a: { action_hash: string; version: number },
  decision: 'approve' | 'reject' | 'request_changes',
  key: string,
  extra: { note?: string; step_up?: string } = {},
) {
  return { decision, action_hash: a.action_hash, expected_version: a.version, idempotency_key: key, ...extra };
}

const SHOWN_MAX = 300;

/** Core's refusal in words, from its own code and detail. Core's free text (a `why`) can be long: a toast shows at most SHOWN_MAX characters. */
export function explain(r: Refusal): string {
  const text = words(r);
  return text.length > SHOWN_MAX ? `${text.slice(0, SHOWN_MAX - 1)}…` : text;
}

function words(r: Refusal): string {
  const d = r.detail ?? {};
  switch (r.code) {
    case 'scope_required':
      return `This client does not hold the “${String(d.scope)}” scope.`;
    case 'not_permitted':
      return `Not permitted: ${String(d.why ?? '')}`;
    case 'conflict':
      return d.why ? String(d.why) : '409 conflict';
    case 'version_conflict':
      return 'This changed since you opened it. It has been read again — act on what is there now.';
    case 'guard_failed':
      return `Refused: ${String(d.reason ?? d.guard ?? 'a guard refused')}`;
    case 'invalid_transition':
      return `Not possible from ${String(d.from)}${d.trigger ? ` (${String(d.trigger)})` : ''}.`;
    case 'policy_denied':
      return `The policy denies it: ${String(d.reason ?? '')}`;
    case 'approval_not_eligible':
      return `This approval cannot be decided now: ${String(d.why ?? '')}`;
    case 'step_up_locked': {
      const minutes = Math.max(1, Math.ceil(Number(d.retry_after_s ?? 0) / 60));
      return `This client’s PIN is locked after too many wrong tries. Try again in ${minutes} minute${minutes === 1 ? '' : 's'}, or do this on the computer running Archeus.`;
    }
    case 'queued_intent_refused':
      return 'Archeus refused a command that was sent late. Nothing was changed.';
    case 'host_not_allowed':
      return 'Only from the computer running Archeus.';
    case 'remote_host_required':
      return 'Only through the configured remote connection to Archeus.';
    case 'core_starting':
      return 'Archeus is starting. Try again in a moment.';
    case 'busy':
      return 'Archeus is busy. It will be retried once.';
    case 'unauthenticated':
      return 'This client is signed out.';
    case 'invalid_request':
      return `Invalid: ${d.field ? String(d.field) + ' ' : ''}${String(d.why ?? '')}`;
    case 'not_found':
      return d.why ? String(d.why) : 'It no longer exists.';
    case 'refused':
      return `Refused: ${String(d.why ?? '')}`;
    case 'network':
      return d.answered
        ? 'The answer was cut off; Core may have applied the change. Run `archeus status` to check.'
        : 'Archeus could not be reached. Nothing was sent.';
    default:
      return `${r.status} ${r.code}`;
  }
}

/** The key for the user's next attempt at the same action: after a network
 * failure nobody knows whether Core applied it, so "try again" must reuse the
 * key (Core then answers the original result); after any answer it is new. */
export const keyAfter = (prev: string, outcome: 'ok' | 'refused' | 'network', fresh = newKey) =>
  outcome === 'network' ? prev : fresh();

/** In-flight gate: a call while one run is pending is dropped, so a double press cannot send twice under two keys. */
export async function once(busy: { current: boolean }, run: () => Promise<void>): Promise<void> {
  if (busy.current) return;
  busy.current = true;
  try {
    await run();
  } finally {
    busy.current = false;
  }
}

/** Retry once, with the same key, only when Core asked for it. */
export const retryable = (r: Refusal) => r.code === 'busy' || r.code === 'core_starting';

// ── the motion preference (§18.4) ──

export type MotionPref = 'system' | 'reduced';

export const motionMode = (systemReduced: boolean, pref: MotionPref): 'full' | 'reduced' =>
  systemReduced || pref === 'reduced' ? 'reduced' : 'full';

/** Why the pairing form's redeem was refused. Admin rights are mentioned only for a refusal about the PIN. */
export function pairingRefused(r: Refusal, pin: string): string {
  if (r.code === 'invalid_pairing_code') return 'This code is not valid any more. Start a new pairing on the computer running Archeus.';
  if (r.code === 'pairing_locked') return 'Pairing is locked for a minute after too many wrong codes. Wait, then start a new pairing.';
  if (r.code === 'network') return 'Archeus could not be reached.';
  if (r.code !== 'invalid_request' || r.detail.field !== 'pin') return explain(r);
  return pin ? 'The PIN is 6 to 12 digits.' : 'This code gives admin rights, so choose a PIN of 6 to 12 digits, then press Pair.';
}
