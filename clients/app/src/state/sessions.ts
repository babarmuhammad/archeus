// Finding a session: the filters, how the address keeps them, and the missions
// a session may continue. The list is filtered here, over Core's whole answer.
import type { Mission, Session } from '../api/generated.ts';

export interface Filters {
  q: string;
  project: string; // an id, or 'none'
  tool: string;
  account: string; // an id, or 'none' for the tool's own
  state: string; // a key of STATE_CHOICES
}

export const FILTERS: Filters = { q: '', project: '', tool: '', account: '', state: '' };
export const PAGE = 100;
export const STATE_CHOICES: [string, string][] = [
  ['open', 'Open'],
  ['closed', 'Closed'],
  ['lost', 'Lost'],
  ['launch_failed', 'Launch failed'],
  ['archived', 'Archived'],
];

const KEYS = Object.keys(FILTERS) as (keyof Filters)[];

export function readFilters(query = ''): Filters {
  const p = new URLSearchParams(query);
  return Object.fromEntries(KEYS.map((k) => [k, p.get(k) ?? ''])) as unknown as Filters;
}

export const writeFilters = (f: Filters) => String(new URLSearchParams(KEYS.filter((k) => f[k]).map((k) => [k, f[k]])));

export const filtering = (f: Filters) => KEYS.some((k) => f[k].trim());

/** A session's state as the list shows it: one of STATE_CHOICES. */
export const stateOf = (x: Session) => (x.archived_at ? 'archived' : x.state === 'OPEN' && x.launch_error ? 'launch_failed' : x.state.toLowerCase());

export interface Names {
  project: (id: string) => string | undefined;
  mission: (id: string) => string | undefined;
}

const fold = (s: string) => s.normalize('NFKC').toLowerCase();

export function findSessions(list: readonly Session[], f: Filters, names: Names): Session[] {
  const q = fold(f.q.trim());
  return list.filter(
    (x) =>
      (!f.project || (x.project_id ?? 'none') === f.project) &&
      (!f.tool || x.harness_id === f.tool) &&
      (!f.account || (x.account_id ?? 'none') === f.account) &&
      (!f.state || stateOf(x) === f.state) &&
      (!q || [x.title, x.project_id && names.project(x.project_id), x.mission_id && names.mission(x.mission_id)].some((t) => !!t && fold(t).includes(q))),
  );
}

const FINISHED = ['COMPLETED', 'FAILED', 'CANCELLED'];

/** Core takes a mission of the session's own workspace and project; a finished
 * one is not offered (Core itself does not refuse it). */
export const missionChoices = (missions: readonly Mission[], x: Session) =>
  missions.filter((m) => m.workspace_id === x.workspace_id && (m.project_id ?? null) === (x.project_id ?? null) && !FINISHED.includes(m.state));
