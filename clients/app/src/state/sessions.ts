// Finding a session: the filters, how the address keeps them, and the missions
// a session may continue. The list is filtered here, over Core's whole answer.
import type { CreateMissionRequest, Mission, Session } from '../api/generated.ts';
import { parse } from '../nav/destinations.ts';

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

/** Whether the address *hash* shows the session list with the filters *query* names, however
 *  it is spelled (`%20` or `+`). */
export function atFilters(hash: string, query: string): boolean {
  const r = parse(hash);
  return r.view === 'control' && r.section === 'sessions' && writeFilters(readFilters(r.query)) === writeFilters(readFilters(query));
}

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

/** The sessions a mission may start from (ADR-0055 clause 2): its own workspace and project,
 * and not an agent's run. */
export const startChoices = (sessions: readonly Session[], m: Mission) =>
  sessions.filter((x) => x.mode !== 'headless' && x.workspace_id === m.workspace_id && (x.project_id ?? null) === (m.project_id ?? null));

/** The setting in words, when no session is chosen. */
export const sessionWord = (p: { session_policy?: string | null; from_project?: { key: string; id: string }[] }) =>
  p.session_policy !== 'new' ? 'Archeus decides' : `always a new one${p.from_project?.some((d) => d.key === 'session_policy') ? ' (from the project)' : ''}`;

/** What the one "Session" control sends: '', 'new', or the id of the session to start from. */
export const sessionChoice = (v: string) =>
  v.startsWith('ses_') ? { session_policy: 'from_session' as const, from_session: v } : { session_policy: (v || null) as 'new' | null, from_session: null };

/** Core takes no agent's run and no deleted session as the start of a mission. */
export const startsMission = (x: Session) => x.mode !== 'headless' && !x.deleted_at && !x.deleting_at;

/** A mission that starts from *x*, named after the first line of its goal. */
export function missionFrom(x: Session, goal: string, key: string): CreateMissionRequest {
  const objective = goal.trim();
  const line = objective.split('\n')[0]!.replace(/\s+/g, ' ').trim();
  return {
    title: [...line].slice(0, 120).join(''),
    objective,
    from_session: x.id,
    ...(x.project_id ? { project_id: x.project_id } : {}),
    idempotency_key: key,
  };
}
