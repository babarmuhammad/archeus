// fyq1802: can Archeus use this tool now, and if not, what is missing. One rule over four
// reads Core already answers; `tool_setup` in the terminal's present.py is its copy, held
// to the same outputs by the parity cases. A read that failed is null and never "ready".
import type { Account, Harness, ProviderTerms, UpdateRow } from '../api/generated.ts';
import { present } from './present.ts';

export type ToolState = 'ready' | 'limited' | 'not' | 'unknown';
export const TOOL_STATES: Record<ToolState, string> = { ready: 'Ready', limited: 'Usable with limits', not: 'Not usable', unknown: 'Not known' };

type Verdict = [ToolState, string, string];
const ABOUT = 'press Check for updates in Control > About';
const AGAIN = 'Read this page again; if it stays, restart Core.';
const NEXT: Record<string, string> = {
  UNAUTHENTICATED: 'Sign in to its folder, then press Check login again on the account under Accounts.',
  LIMITED: 'Wait for the provider limit to reset, or add another account.',
};

const first = (a: Account) => a.resource_policy?.priority ?? Infinity;

/** The ids Core would not use because rotating across subscriptions is not permitted. */
function heldBack(mine: Account[], rotation: string | undefined): Set<string> {
  if (rotation === 'permitted') return new Set();
  const subs = mine.filter((a) => a.resource_policy && a.auth_kind === 'subscription_oauth');
  subs.sort((a, b) => first(a) - first(b) || (a.id < b.id ? -1 : 1));
  return new Set(subs.slice(1).map((a) => a.id));
}

const label = (a: Account) => present('account_health', a.health).label ?? String(a.health);

function verdict(name: string, h: Harness | undefined, row: UpdateRow | null, mine: Account[] | null, held: Set<string>, can: string[],
  term: string | null, harnesses: unknown, updates: unknown): Verdict {
  if (harnesses === null) return ['unknown', 'The list of tools Archeus runs could not be read.', AGAIN];
  const looked = row?.programs?.length ? ` (looked for: ${row.programs.join(', ')})` : '';
  const missing: Verdict = ['not', `${name} was not found on the computer running Archeus${looked}.`, `Install ${name} there, then read this page again.`];
  const nothing = `Nothing to set up here: use ${name} on its own.`;
  if (!h) return row!.state === 'not_installed' ? missing : ['not', `Archeus cannot run work with ${name} yet.`, nothing];
  if (h.unprobed) return ['unknown', `Archeus could not look for ${name}.`, 'Restart Core and read this page again; Core’s log names the failure.'];
  if (!h.installed) {
    if (!row && updates !== null) return ['not', `Archeus does not find ${name}, or it is switched off in its settings.`, 'Install it, or switch it on in the settings, then read this page again.'];
    if (row && row.state !== 'not_installed') return ['not', `The version check finds ${name}, but the part of Archeus that runs it does not.`, AGAIN];
    return missing;
  }
  if (!can.length) return ['not', `Archeus cannot run work with ${name} yet.`, nothing];
  const opens = h.capabilities.includes('interactive');
  const blocked: ToolState = opens ? 'limited' : 'not';
  const still = opens ? ' It can still open sessions.' : '';
  if (can.some((c) => c !== 'open sessions')) {
    if (term === null) return ['unknown', 'Whether you allow automated calls could not be read.', AGAIN];
    if (term !== 'permitted') {
      const why = term === 'unknown' ? `You have not said whether Archeus may make automated calls with ${name}, so it sends it no work.` : `You refused automated calls with ${name}, so Archeus sends it no work.`;
      return [blocked, why + still, `If your provider’s terms allow it, run on the computer running Archeus: archeus terms ${h.id} permit`];
    }
    if (mine === null) return ['unknown', 'The accounts could not be read.', AGAIN];
    if (h.execution && h.breaker) {
      return h.breaker.state === 'open'
        ? ['limited', `${name} failed to start, so no mission starts on it for now: ${h.breaker.error ?? 'no reason recorded'}.`, `Wait until ${h.breaker.until}, or fix what the error names.`]
        : ['limited', `${name} failed to start not long ago; one task may try now.`, 'Resume a mission to try it again.'];
    }
    if (!mine.length) return ['limited', `No account is added for ${name}: Archeus would use the sign-in ${name} already has, unchecked and without your limits.`, 'Add an account under Accounts.'];
    const routed = mine.filter((a) => a.resource_policy && !held.has(a.id));
    if (!routed.some((a) => a.health === 'AVAILABLE' || a.health === 'CONSTRAINED')) {
      const weak = routed.find((a) => a.health === 'DEGRADED');
      if (weak) return ['limited', `No account of ${name} is healthy: ${weak.label} is ${label(weak)}, used only as a fallback.`, 'Add another account, or wait for a run on it to succeed.'];
      const why = mine.map((a) => `${a.label} is ${a.resource_policy ? label(a) : 'left out: it has no resource rules'}`).join(', ');
      return [blocked, `No account of ${name} can take work: ${why}.${still}`, NEXT[routed[0]?.health ?? ''] ?? 'Add another account under Accounts.'];
    }
  } else return ['limited', `Archeus can only open sessions with ${name}.`, 'Open one from Control > Sessions.'];
  if (updates === null) return ['unknown', 'The versions could not be read.', AGAIN];
  if (row?.state === 'not_installed') return ['limited', `Archeus can start ${name}, but the version check does not find it.`, AGAIN];
  const next = row?.state === 'update_available' ? `An update is waiting${row.command ? `; run: ${row.command}` : '.'}`
    : row?.state === 'not_checked' ? `Nothing is needed. To learn whether it is current, ${ABOUT}.`
    : row?.state === 'check_failed' ? `Nothing is needed. The last update check failed; ${ABOUT} to try again.`
    : 'Nothing to do.';
  return ['ready', `Archeus can ${can.join(', ')}.`, next];
}

export function toolSetup(harnesses: Harness[] | null, updates: UpdateRow[] | null, accounts: Account[] | null, terms: ProviderTerms[] | null) {
  const rows = (updates ?? []).filter((r) => r.id !== 'archeus');
  const ids = [...new Set([...(harnesses ?? []), ...rows].map((x) => x.id))].sort();
  return ids.map((id) => {
    const h = harnesses?.find((x) => x.id === id);
    const row = rows.find((x) => x.id === id) ?? null;
    const name = row?.name ?? id;
    const term = terms && terms.find((t) => t.id === id);
    const mine = accounts && accounts.filter((a) => a.harness_id === id);
    const held = heldBack(mine ?? [], term?.rotation);
    const can = !h?.installed ? [] : [
      h.execution && 'run missions',
      h.capabilities.includes('interactive') && 'open sessions',
      h.calls && h.capabilities.includes('headless') && 'answer its own calls',
    ].filter((c): c is string => !!c);
    const [state, why, next] = verdict(name, h, row, mine, held, can, terms === null ? null : term?.headless ?? 'unknown', harnesses, updates);
    return {
      id, name, programs: row?.programs ?? [], update: row, can, state, why, next,
      accounts: (mine ?? []).map((a) => `${a.label}: ${label(a)}${!a.resource_policy ? ', no resource rules, so never used' : held.has(a.id) ? ', not used until you allow rotation' : ''}`),
    };
  });
}
