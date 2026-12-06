// The composer's slash menu (T-153 S10): which catalogue rows a typed "/" shows,
// what a pick leaves in the composer, and the command tag a send carries. Core
// re-parses the text; the tag is only a hint, so this module decides no permission.
import type { Command } from '../api/generated.ts';

export type Picked = { name: string; text: string };

/** The name typed after "/", or null when the menu stays closed. "//" is the escape, not a menu. */
export function slashPrefix(text: string): string | null {
  if (!text.startsWith('/') || text.startsWith('//')) return null;
  const word = text.slice(1);
  return /\s/.test(word) ? null : word.toLowerCase();
}

/** The rows whose name or an alias starts with the typed prefix, in catalogue order. */
export function slashRows(cmds: readonly Command[], prefix: string): Command[] {
  return cmds.filter((c) => [c.name, ...c.aliases].some((n) => n.startsWith(prefix)));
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
