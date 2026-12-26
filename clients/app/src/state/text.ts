/** A value as text only when it is a string. Core's rows say what a name is; a number,
 * an object or a list in that slot is not a name, so it prints as nothing and the
 * caller falls back to its own words. */
export function ownText(v: unknown): string {
  return typeof v === 'string' ? v : '';
}
