// Server names index plain-object tables: an inherited name (`constructor`,
// `__proto__`, `toString`) must read as unknown, never as an Object member.
export const own = <T>(t: Record<string, T>, k: string): T | undefined => (Object.hasOwn(t, k) ? t[k] : undefined);
