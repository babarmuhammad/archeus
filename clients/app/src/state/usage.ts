// The Usage page's words (fyq1766). Pure: the node tests run it directly.

export const GROUPS = [
  { by: 'account', label: 'Account' },
  { by: 'project', label: 'Project' },
  { by: 'day', label: 'Day (UTC)' },
  { by: 'mission', label: 'Mission' },
] as const;

export type GroupBy = (typeof GROUPS)[number]['by'];

export interface UsageRow {
  calls: number;
  tokens_in: number | null;
  tokens_out: number | null;
  cache_read: number | null;
  cache_write: number | null;
  cost_usd: number | null;
  complete: boolean;
}

/** Core sorts ascending with the unattributed row last; a day list reads newest first. */
export function newestFirst<T extends object>(rows: readonly T[], by: GroupBy): T[] {
  if (by !== 'day') return [...rows];
  const none = (r: T) => (r as { day?: unknown }).day === null;
  return [...rows.filter((r) => !none(r)).reverse(), ...rows.filter(none)];
}

const count = (n: number) => n.toLocaleString('en-US');
// under a dollar, four places: a real cost must not read as $0.00
const money = (n: number) => `$${n.toFixed(n !== 0 && Math.abs(n) < 1 ? 4 : 2)}`;

/** A figure nobody reported is unknown, never 0; one summed over a partial report is a lower bound. */
export function usageFigures(r: UsageRow): [string, string][] {
  const say = (v: number | null, show: (n: number) => string) => (v === null ? 'unknown' : r.complete ? show(v) : `at least ${show(v)}`);
  return [
    ['Calls', count(r.calls)],
    ['Tokens in', say(r.tokens_in, count)],
    ['Tokens out', say(r.tokens_out, count)],
    ['Cache read', say(r.cache_read, count)],
    ['Cache write', say(r.cache_write, count)],
    ['Cost', say(r.cost_usd, money)],
  ];
}
