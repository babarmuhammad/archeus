// "To review" (P22 row 24): the order of one review, its keys and its words.
// Pure; surfaces/Review.tsx draws it.

export interface Queue {
  order: string[];
  pos: number;
  skipped: number;
}

/** The order is fixed here, oldest observed first, so an item never moves under
 * the person's finger; what arrives later waits for the next review. */
export function startReview(items: readonly { id: string; state: string; observed_at?: unknown }[]): Queue {
  const at = (k: { observed_at?: unknown }) => String(k.observed_at ?? '');
  // equal times keep Core's order, which is oldest first too (the sort is stable)
  const order = items.filter((k) => k.state === 'CANDIDATE').sort((a, b) => at(a).localeCompare(at(b)));
  return { order: order.map((k) => k.id), pos: 0, skipped: 0 };
}

export const current = (q: Queue): string | undefined => q.order[q.pos];

export type How = 'confirmed' | 'rejected' | 'skipped' | 'passed';

/** Past *id*; a late answer for an item already left changes nothing. */
export function move(q: Queue, id: string, how: How): Queue {
  if (current(q) !== id) return q;
  return { ...q, pos: q.pos + 1, skipped: q.skipped + (how === 'skipped' ? 1 : 0) };
}

export function said(how: How, left: number, title = '', state = ''): string {
  const what =
    how === 'passed' ? `“${title}” was already decided (${state.toLowerCase()}); passed over.` : `${how[0].toUpperCase()}${how.slice(1)}.`;
  return `${what} ${left} left.`;
}

export type Decision = 'confirm' | 'reject' | 'skip';

const KEYS: Record<string, Decision> = { c: 'confirm', r: 'reject', s: 'skip' };

export function reviewKey(e: { key: string; ctrlKey?: boolean; metaKey?: boolean; altKey?: boolean; repeat?: boolean; target: unknown }): Decision | null {
  if (e.ctrlKey || e.metaKey || e.altKey || e.repeat) return null; // a held key would decide items nobody read
  const t = e.target as { isContentEditable?: boolean; matches?: (s: string) => boolean } | null;
  if (t?.isContentEditable || t?.matches?.('input, textarea, select')) return null;
  return KEYS[e.key.toLowerCase()] ?? null;
}

interface Link {
  rel?: unknown;
  src_kind?: unknown;
  src_id?: unknown;
  dst_kind?: unknown;
  dst_id?: unknown;
  valid_until?: unknown;
}

/** The items Core links to this one as replaced by it or contradicting it. */
export function beside(k: { id: string; supersedes_id?: unknown; relations: readonly Link[] }): { id: string; how: 'replaces' | 'contradicts' }[] {
  const out: { id: string; how: 'replaces' | 'contradicts' }[] = [];
  if (typeof k.supersedes_id === 'string') out.push({ id: k.supersedes_id, how: 'replaces' });
  for (const r of k.relations) {
    if (r.rel !== 'contradicts' || r.valid_until || r.src_kind !== 'knowledge_item' || r.dst_kind !== 'knowledge_item') continue;
    const other = String(r.src_id === k.id ? r.dst_id : r.src_id);
    if (!out.some((x) => x.id === other)) out.push({ id: other, how: 'contradicts' });
  }
  return out;
}
