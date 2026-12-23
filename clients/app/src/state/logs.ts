// The Logs page's paging and words (fyq1766). Pure: the node tests run it directly.
import type { Event } from '../api/generated.ts';
import { badge, words } from './present.ts';

export const PAGE = 50;

/** `GET /v1/events` only reads forward, so page *n* back from *head* is the
 * window `after < seq <= upper`; null: nothing kept that far back. */
export function logWindow(head: number, floor: number, n: number): { after: number; upper: number } | null {
  const low = Math.max(0, floor - 1);
  const upper = head - n * PAGE;
  return upper <= low ? null : { after: Math.max(low, upper - PAGE), upper };
}

/** A read of a window, newest first; a gap in the seqs can bring rows past it.
 * Progress ticks (up to one a second per running attempt) would bury what was done. */
export const pageEvents = (events: readonly Event[], upper: number): Event[] => events.filter((e) => e.seq <= upper && e.type !== 'execution.progress').reverse();

/** A state change in the app's state words; every other type as Core names it. */
export function eventWords(e: Event): string {
  const to = e.payload.to;
  return e.type.endsWith('.state_changed') && typeof to === 'string' ? `${words(e.subject.kind)}: ${badge(e.subject.kind, to).label}` : e.type;
}

export const ofKind = (events: readonly Event[], kind: string): Event[] => (kind ? events.filter((e) => e.subject.kind === kind) : [...events]);
