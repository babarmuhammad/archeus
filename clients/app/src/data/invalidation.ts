// Which cached reads a stream frame makes stale (p16-design-gate §14.2).
// Frames carry identities only (ADR-0009): a frame never changes what is on
// screen, it only says which reads to repeat. A subject kind with no rule
// makes nothing stale — a view can be late, never wrong. Pure.
import { RULES } from './rules.ts';
import { seg } from '../api/generated.ts';

/** Per subject kind, the read paths it can change: clients/app/tokens/invalidation.json,
 * generated into ./rules.ts (p17-design-gate A1). `{id}` is the subject's id, `*` one
 * path segment, a trailing `**` any rest (query included). */
export { RULES };

function compile(pattern: string, id: string): RegExp {
  const esc = (s: string) => s.replace(/[.+?^${}()|[\]\\*]/g, '\\$&');
  let rest = pattern;
  let tail = '(\\?.*)?';
  if (rest.endsWith('**')) {
    rest = rest.slice(0, -2);
    tail = '.*';
  }
  const body = rest
    .split('{id}')
    .map((part) => part.split('*').map(esc).join('[^/?]+'))
    .join(esc(seg(id)));
  return new RegExp('^' + body + tail + '$');
}

/** A predicate over cache keys (read paths) for one frame. */
export function staleBy(frame: { event: string; data?: unknown }): (path: string) => boolean {
  const subject = (frame.data as { subject?: { kind?: string; id?: string } } | undefined)?.subject;
  // mirrors archeus/cli/tui/sync.py: a non-string or over-long id stales nothing (0 and false are not ids; an explicit '' names no object, a missing id is substituted as '')
  const raw = subject?.id ?? '';
  if (typeof raw !== 'string' || raw.length > 200 || subject?.id === '') return () => false;
  const id = raw;
  const rules = subject?.kind && Object.hasOwn(RULES, subject.kind) ? RULES[subject.kind] : [];
  // a dot-only id names no object, so no read path can carry it (seg refuses it)
  const rx = /^\.+$/.test(id) ? [] : rules.map((p) => compile(p, id));
  return (path) => rx.some((r) => r.test(path));
}
