// What Archeus knows about one project: its numbers, and the filtered Knowledge
// list each one leads to (the terminal's twin is in cli/tui/present.py). Pure.
import { href } from '../nav/destinations.ts';

export const KNOWLEDGE_TYPES = ['FACT', 'DECISION', 'LESSON', 'PREFERENCE', 'STANDARD', 'ARCHITECTURE', 'REFERENCE', 'ENTITY'];
/** `PAST` is not a Core state: confirmed, with a valid-until date that has gone by. */
export const KNOWLEDGE_STATES = ['CANDIDATE', 'CONFIRMED', 'PAST', 'SUPERSEDED', 'RETRACTED', 'EXPIRED'];
export const PAST_WORDS = 'confirmed, past its valid-until date';
export const NO_PROJECT = 'none';
export const NO_PROJECT_WORDS = 'No project (rules that hold everywhere)';

export interface KnowledgeFilter {
  project: string; // '' every project, NO_PROJECT, or a project id
  state: string;
  type: string;
}

interface Item {
  type: string;
  state: string;
  project_id?: unknown;
  valid_until?: unknown;
}

export function filterFromQuery(query?: string): KnowledgeFilter {
  const q = new URLSearchParams(query);
  const one = (k: string, all: string[]) => (all.includes(q.get(k) ?? '') ? q.get(k)! : '');
  return { project: q.get('project') ?? '', state: one('state', KNOWLEDGE_STATES), type: one('type', KNOWLEDGE_TYPES) };
}

export function knowledgeHref(f: Partial<KnowledgeFilter>): string {
  const q = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();
  return href({ view: 'world', knowledge: true, ...(q ? { query: q } : {}) });
}

/** What Core can filter; "no project" and "past" are cut from its answer here. */
export function coreQuery(f: KnowledgeFilter): { project?: string; state?: 'CANDIDATE' | 'CONFIRMED' | 'SUPERSEDED' | 'RETRACTED' | 'EXPIRED'; type?: string } {
  const state = (f.state === 'PAST' ? 'CONFIRMED' : f.state) as 'CANDIDATE' | 'CONFIRMED' | 'SUPERSEDED' | 'RETRACTED' | 'EXPIRED' | '';
  return { ...(f.project && f.project !== NO_PROJECT ? { project: f.project } : {}), ...(state ? { state } : {}), ...(f.type ? { type: f.type } : {}) };
}

/** As Core's context assembly reads it: an end that cannot be read has passed. */
export function pastDue(k: { valid_until?: unknown }, now: number): boolean {
  if (k.valid_until == null) return false;
  // a time without a zone is UTC, as Core reads it; the browser would take its own
  const said = String(k.valid_until);
  const at = Date.parse(/[T ]\d\d:[^Z+-]*$/i.test(said) ? `${said}Z` : said);
  return Number.isNaN(at) || now > at;
}

export function filterItems<T extends Item>(items: readonly T[], f: KnowledgeFilter, now: number): T[] {
  return items.filter(
    (k) =>
      (f.project !== NO_PROJECT || !k.project_id) &&
      (!f.state || (f.state === 'PAST' ? k.state === 'CONFIRMED' && pastDue(k, now) : k.state === f.state)) &&
      (!f.type || k.type === f.type),
  );
}

export interface Num {
  n: number; // 0: said in words, with nothing to open
  words: string;
  state: string;
  type: string;
}

export function knownNumbers(items: readonly Item[], now: number): { all: Num[]; types: { type: string; nums: Num[] }[] } {
  const count = (state: string, type: string) => filterItems(items, { project: '', state, type }, now).length;
  const num = (state: string, type: string, words: (n: number) => string): Num => {
    const n = count(state, type);
    return { n, words: words(n), state, type };
  };
  const confirmed = num('CONFIRMED', '', (n) => (n ? `${n} confirmed` : 'Nothing confirmed yet.'));
  const waiting = num('CANDIDATE', '', (n) => (n ? `${n} waiting for confirmation` : 'Nothing waits for confirmation.'));
  const past = num('PAST', '', (n) => (!n ? 'None of the confirmed is past its valid-until date.' : n === 1 ? '1 confirmed item is past its valid-until date' : `${n} confirmed items are past their valid-until date`));
  const types = KNOWLEDGE_TYPES.map((type) => ({
    type,
    nums: [
      num('CONFIRMED', type, (n) => `${n} confirmed`),
      num('CANDIDATE', type, (n) => `${n} waiting for confirmation`),
      num('PAST', type, (n) => `${n} past ${n === 1 ? 'its' : 'their'} valid-until date`),
    ].filter((x) => x.n),
  })).filter((t) => t.nums.length);
  return { all: confirmed.n ? [confirmed, waiting, past] : [confirmed, waiting], types };
}
