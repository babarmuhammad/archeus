// The CLAUDE.md page's rules for unsaved text (fyq1768). Pure: the node tests run it directly.

/** What the person typed, and the hash of the file they typed over. */
export interface Draft {
  text: string;
  base: string;
}

export interface OnDisk {
  text: string;
  hash: string;
}

/** The draft after a keystroke: null when there is nothing left to lose. It keeps the
 * hash it started from, so a file changed meanwhile is never silently overwritten. */
export function typed(disk: OnDisk, draft: Draft | undefined, text: string): Draft | null {
  return text === disk.text ? null : { text, base: draft?.base ?? disk.hash };
}

export function editor(disk: OnDisk, draft: Draft | undefined): { text: string; dirty: boolean; changedElsewhere: boolean; base: string } {
  if (!draft || draft.text === disk.text) return { text: disk.text, dirty: false, changedElsewhere: false, base: disk.hash };
  return { text: draft.text, dirty: true, changedElsewhere: draft.base !== disk.hash, base: draft.base };
}
