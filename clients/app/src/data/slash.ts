// The composer's slash menu (T-153 S10): which catalogue rows a typed "/" shows,
// what a pick leaves in the composer, and the command tag a send carries. Core
// re-parses the text; the tag is only a hint, so this module decides no permission.
import type { Command, ReadAnswer } from '../api/generated.ts';

export type Picked = { name: string; text: string };

/** The name typed after "/", or null when the menu stays closed. "//" is the escape, not a menu. */
export function slashPrefix(text: string): string | null {
  if (!text.startsWith('/') || text.startsWith('//')) return null;
  const word = text.slice(1);
  return /\s/.test(word) ? null : word.toLowerCase();
}

/** The rows whose name or an alias starts with the typed prefix, in catalogue order. */
export function slashRows(cmds: readonly Command[], prefix: string): Command[] {
  return cmds.filter((c) => [c.name, ...c.aliases].some((n) => n.toLowerCase().startsWith(prefix)));
}

/** The Send key's identity: the text, plus the pick's name while the tag still applies. A retry
 *  reuses its key only for the same tagged or untagged payload, never a mix of the two. */
export function sendSig(picked: Picked | null, text: string): string {
  return picked && picked.text === text ? `${text}\u0000${picked.name}` : text;
}

/** The next selectable row from `at` in direction `dir`; disabled rows are skipped and the ends hold. */
export function stepActive(rows: readonly Command[], at: number, dir: 1 | -1): number {
  let i = at;
  for (let n = 0; n < rows.length; n++) {
    const j = i + dir;
    if (j < 0 || j >= rows.length) break;
    i = j;
    if (rows[i].available) return i;
  }
  return at;
}

/** The composer text a pick leaves, or null for an unavailable row (it cannot be picked). */
export function pickRow(row: Command | undefined): string | null {
  return row && row.available ? `/${row.name} ` : null;
}

/** The send body: the command tag only when the text is still the one a pick filled. */
export function commandBody(picked: Picked | null, text: string, commandId: string): { command?: { name: string; command_id: string } } {
  return picked && picked.text === text ? { command: { name: picked.name, command_id: commandId } } : {};
}

/** The READ command's answer when the send returned one, else null (a MessagePosted answer). */
export function readAnswerOf(out: unknown): ReadAnswer | null {
  return typeof out === 'object' && out !== null && (out as { kind?: unknown }).kind === 'read' ? (out as ReadAnswer) : null;
}

const READ_DEPTH = 4;

function rowsOf(v: unknown, label: string, depth: number): [string, string][] {
  if (v === null || v === undefined) return [[label, 'none']];
  if (Array.isArray(v)) {
    if (v.every((x) => x === null || typeof x !== 'object')) return [[label, v.length ? v.map(String).join(', ') : 'none']];
    if (depth >= READ_DEPTH) return [[label, 'nested deeper than shown']];
    return v.flatMap((x, i) => rowsOf(x, `${label} ${i + 1}`, depth + 1));
  }
  if (typeof v === 'object') {
    if (depth >= READ_DEPTH) return [[label, 'nested deeper than shown']];
    return Object.entries(v).flatMap(([k, x]) => rowsOf(x, `${label} · ${k}`, depth + 1));
  }
  return [[label, String(v)]];
}

/** A READ result as label and value rows: nested keys joined by " · ", list items numbered, no JSON. */
export function readRows(result: unknown): [string, string][] {
  if (typeof result !== 'object' || result === null) return rowsOf(result, 'result', 0);
  return Object.entries(result).flatMap(([k, v]) => rowsOf(v, k, 0));
}

/** The read answers kept on screen: the newest 50 (a session's reads do not grow without bound). */
export function keepAnswers<T>(list: T[], answer: T): T[] {
  return [...list, answer].slice(-50);
}
