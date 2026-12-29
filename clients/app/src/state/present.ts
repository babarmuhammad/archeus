// How a row LOOKS (p16-design-gate §6). Every function here maps fields Core
// returned to text and glyphs; none decides what a state means, whether an
// action is allowed, where work runs or whether it is done — those are the
// rows' (P9–P15). Pure: the node tests and the mutation suite run it directly.
import { CLASSES, ID_KINDS, LABELS, PRESENTATION, TRIGGERS } from './presentation.ts';
import { own } from './own.ts';

const entry = <T>(t: Record<string, Record<string, T>>, machine: string, state: string): T | undefined => {
  const row = own(t, machine);
  return row ? own(row, state) : undefined;
};

/** Whether the state machine has *trigger* from *state* at all — what a button
 * may be offered for. Whether it may fire now is Core's (guards, P9). */
export const offers = (machine: string, state: string, ...trigger: string[]) =>
  trigger.some((t) => entry(TRIGGERS, machine, state)?.includes(t) ?? false);

const UNCANCELLABLE: Record<string, string> = {
  RUNNING: 'The task is running: stop its execution first.',
  ROUTING: 'The task is being dispatched: try again in a moment.',
  AWAITING_APPROVAL: 'The task waits for your approval: decide that first.',
  VERIFYING: 'The task is being verified: wait for the verdict.',
};
type PlanTaskRow = { key: string; title: string; kind?: string; state: string; depends_on?: readonly string[] | null };

/** Owner Q444: why the task *key* cannot be cancelled now (null when Core would take it) and
 * what the confirmation says. Core decides; this only spares a refused press. */
export function taskCancel(mission: string, inForce: boolean, tasks: readonly PlanTaskRow[], key: string): { why: string | null; confirm: string } {
  const t = tasks.find((x) => x.key === key)!;
  const why = ['COMPLETED', 'CANCELLED', 'FAILED'].includes(mission) ? 'The mission has ended.'
    : !inForce ? 'This plan is not in force.'
    : offers('task', t.state, 'cancel') ? null
    : own(UNCANCELLABLE, t.state) ?? 'The task is already closed.';
  // Core's cascade (Q438): every pending task that waits for a cancelled one, however far
  const gone = new Set([key, ...tasks.filter((x) => x.state === 'CANCELLED').map((x) => x.key)]);
  const after: PlanTaskRow[] = [];
  for (let more = true; more; ) {
    more = false;
    for (const x of tasks) {
      if (x.state === 'PENDING' && !gone.has(x.key) && (x.depends_on ?? []).some((d) => gone.has(d))) {
        gone.add(x.key);
        after.push(x);
        more = true;
      }
    }
  }
  let confirm = `Cancel task ${t.key} · ${t.title}. A cancelled task does not come back. `
    + (after.length
      ? `These tasks depend on it and are cancelled too when the mission next runs: ${tasks.filter((x) => after.includes(x)).map((x) => `${x.key} · ${x.title}`).join(', ')}.`
      : 'No other task depends on it.');
  confirm += tasks.every((x) => x.kind === 'human' || gone.has(x.key))
    ? ' That leaves no task to run, so there will be no result and the mission will be blocked.'
    : ' You will have to accept the result without what was cancelled.';
  if (mission === 'BLOCKED' || mission === 'PAUSED') confirm += ` The mission stays ${mission.toLowerCase()} until you resume it.`;
  return { why, confirm };
}

/** Q321: what an attempt's incomplete end-of-work report holds, in words; null when it holds
 * nothing. Core counts every attempt of the plan in force, not only the last. */
export function handbackSaid(e: { attempt: number; report_status?: unknown; handback_waiver?: unknown }, task: string): string | null {
  if (!e.report_status || e.handback_waiver) return null;
  return `Attempt ${e.attempt} of ${task} ended ${e.report_status === 'report_missing' ? 'without its report' : 'with an incomplete report'} (goal, decisions taken, next steps). The mission cannot be marked Done, your Accept included, until you waive the report with a reason.`;
}

// ── a policy rule of the person's own ──

export interface RuleDraft {
  where: 'all' | 'project' | 'mission';
  ref: string;
  cls: string;
  decision: 'ALLOW' | 'ASK' | 'DENY' | 'LIMIT';
  limit: 'branches' | 'paths' | 'hosts' | 'environments';
  patterns: string;
  outside: 'ASK' | 'DENY';
  expires: string;
  example: string;
}

const ONE_OF = { branches: 'branch', paths: 'path', hosts: 'host', environments: 'environment' };

/** The rule a draft stands for, the action it is tried on, and why it cannot be sent yet.
 * A project rule is tried inside that project's newest mission: the simulation has no other
 * way to say which project it is in. Core judges both. */
export function ruleForm(d: RuleDraft, today: string, missions: readonly { id: string; project_id?: string | null }[]) {
  const patterns = d.patterns.split(',').map((x) => x.trim()).filter(Boolean);
  const example = d.example.trim();
  const limited = d.decision === 'LIMIT';
  const why = d.where !== 'all' && !d.ref ? `Choose the ${d.where}.`
    : limited && !patterns.length ? `Say which ${d.limit} are allowed.`
    : limited && !example ? `Give one ${ONE_OF[d.limit]} to try the rule on.`
    : d.expires && !(/^\d{4}-\d{2}-\d{2}$/.test(d.expires) && d.expires >= today) ? 'The expiry is today or later, written YYYY-MM-DD.'
    : null;
  const mission = d.where === 'mission' ? d.ref || null
    : d.where === 'project' ? (missions.filter((m) => m.project_id === d.ref).at(-1)?.id ?? null) : null;
  return {
    why,
    untried: d.where === 'project' && !mission ? 'This project has no mission yet, so the rule cannot be tried on it.' : null,
    warning: d.decision === 'DENY' ? 'A deny is locked: a more specific rule cannot undo it.'
      : d.decision === 'ALLOW' ? 'An allow lets agents act without asking you.'
      : limited ? 'Inside these limits an allow lets agents act without asking you.' : null,
    rule: {
      scope_level: ({ all: 'USER', project: 'PROJECT', mission: 'MISSION' } as const)[d.where],
      scope_ref: d.where === 'all' ? null : d.ref,
      action_class: d.cls,
      decision: d.decision === 'LIMIT' ? ('ALLOW_WITHIN_BOUNDARY' as const) : d.decision,
      boundary: limited ? { [d.limit]: patterns } : null,
      outside: limited ? d.outside : ('ASK' as const),
      expires_at: d.expires ? `${d.expires}T23:59:59Z` : null,
    },
    action: {
      class: d.cls,
      target: '(any)',
      ...(!limited || !example ? {} : d.limit === 'paths' ? { paths: [example] } : { [ONE_OF[d.limit]]: example }),
    },
    mission_id: mission,
  };
}

/** A rule's limits and expiry in words, '' when it has none. */
export function ruleLimits(r: Record<string, unknown>): string {
  const out: string[] = [];
  const b = (r.boundary ?? null) as Record<string, string[] | string> | null;
  if (b) {
    for (const [k, v] of Object.entries(b)) out.push(`only on ${k.replace(/_/g, ' ')} ${Array.isArray(v) ? v.join(', ') : v}`);
    if (r.outside === 'DENY') out.push('denied elsewhere');
  }
  if (typeof r.expires_at === 'string') out.push(`until ${r.expires_at.slice(0, 10)}`);
  return out.join(' · ');
}

/** What Stop says before it is sent: an executing mission becomes blocked, a paused one
 * stays paused. */
export const stopConfirm = (mission: string) =>
  `Stop every execution of this mission now. Their processes are killed; ${mission === 'PAUSED' ? 'the mission stays paused' : 'the mission waits for you, blocked'}, and resuming it dispatches the work again.`;

// ── connecting an account ──

/** Where each harness keeps a login: its home variable, its program, how it asks, and
 * what a blank folder means. */
const LOGINS: Record<string, { env: string; run: string; then: string; blank: string }> = {
  claude_code: {
    env: 'CLAUDE_CONFIG_DIR', run: 'claude', then: 'Type /login in it, sign in, then exit.',
    blank: 'Leave the folder empty to use the login Claude Code already has on the computer running Archeus (normally the .claude folder in your user folder). A second account needs its own folder.',
  },
  pi: {
    env: 'PI_CODING_AGENT_DIR', run: 'pi', then: 'Sign in when pi asks, then exit.',
    blank: 'pi needs its folder, as a full path (normally .pi/agent in your user folder).',
  },
};
const NO_LOGIN_KIND = 'For Claude Code, Archeus can only check a subscription sign-in.';

/** What the add-account form says for this harness, login kind and folder: why it cannot
 * be sent (null when Core would take it), what a blank folder means, and a warning. */
export function accountForm(harness: string, kind: string, folder: string): { why: string | null; hint: string; note: string | null } {
  return {
    why: folder && !/^([A-Za-z]:[\\/]|\\\\|\/)/.test(folder) ? 'Give the full path of the folder, not a shortened one.'
      : !folder && harness === 'pi' ? 'pi needs the full path of its folder.'
      : null,
    hint: own(LOGINS, harness)?.blank ?? 'Leave the folder empty for this harness’s default login.',
    note: harness === 'claude_code' && kind !== 'subscription_oauth' ? NO_LOGIN_KIND : null,
  };
}

/** What the login check found for a new account, and how to log in when it found none.
 * *folder* is what the person typed: Core does not send an account's folder back. */
export function accountAdded(harness: string, kind: string, health: string, folder: string): { text: string; steps: string[] } {
  if (health === 'AVAILABLE') return { text: 'Login found. Archeus can use this account.', steps: [] };
  if (health !== 'UNAUTHENTICATED') return { text: 'Added. Archeus could not check the login, so no work is sent to this account.', steps: [] };
  if (harness === 'claude_code' && kind !== 'subscription_oauth') return { text: `Added, but no login was found. ${NO_LOGIN_KIND}`, steps: [] };
  const login = own(LOGINS, harness);
  const steps = !login ? ['Log in with the harness’s own program, in that folder.']
    : [
      // the folder's shape says which system it is on
      !folder ? `Run: ${login.run}`
        : folder.startsWith('/') ? `Run: ${login.env}='${folder.replace(/'/g, "'\\''")}' ${login.run}`
        : `Run in PowerShell: $env:${login.env} = '${folder.replace(/'/g, "''")}'; ${login.run}`,
      login.then,
    ];
  return { text: 'Added, but no login was found. Log in as below, then press “Check login again” on this account.', steps };
}

/** Whether *state* ends its machine: no trigger leaves it (a mission's
 * COMPLETED and CANCELLED). Core still refuses whatever it refuses. */
export const ended = (machine: string, state: string) => !entry(TRIGGERS, machine, state)?.length;

const STOPPED: Record<string, string> = {
  user: 'stopped by you',
  estop: 'stopped by the emergency stop',
  ceiling: 'stopped: the account reached its ceiling',
  limit: 'stopped: the account reached its usage limit',
  pause_timeout: 'stopped: it did not pause in time',
  cancel: 'stopped: its mission was cancelled',
  binding: 'stopped: what it was bound to changed',
  resume_failed: 'stopped: its kept session could not be resumed; the next attempt starts fresh',
  disarmed: 'stopped: Archeus was disarmed',
  workspace: 'stopped: its workspace could not be made',
  path_too_long: 'stopped: its workspace path is too long for Git; use a shorter Archeus folder',
  no_handover: 'stopped: the session its mission starts from could not be handed over',
  spawn: 'stopped: its agent CLI could not start a process; Archeus tries again',
  pressure: 'stopped: its context was nearly full, so Archeus handed it off',
  handoff_user: 'stopped: you handed it off',
  policy_missing: 'stopped: its account has no policy to check the ceiling by',
  output_idle: 'stopped: it wrote no output for 20 minutes',
  stream_unreadable: 'stopped: Archeus could not read its output',
};
const FAILED: Record<string, string> = {
  resource: 'the account or its provider failed',
  auth: "the account's sign-in failed",
  limit: 'the account reached its usage limit',
  task: 'the work itself failed',
};

/** Why an attempt ended badly, in words, from the fields Core recorded
 * (rulebook Appendix B: "✕ red + plain reason; raw code under Details");
 * null for an attempt that did not fail. */
export function endReason(x: { state: string; exit_reason?: unknown; stop_reason?: unknown; failure?: unknown }): string | null {
  if (present('execution', x.state).cls !== 'failed') return null;
  const s = (v: unknown) => (typeof v === 'string' ? v : '');
  switch (s(x.exit_reason)) {
    case 'killed':
      return own(STOPPED, s(x.stop_reason)) ?? 'stopped';
    case 'lost':
      return 'Archeus lost its process';
    case 'rejected':
      return 'an approval it needed was rejected';
    case 'abandoned':
      return 'it never started';
    default:
      return `it ended with an error: ${own(FAILED, s(x.failure)) ?? 'the process exited with an error'}`;
  }
}

export interface Look {
  cls: string;
  glyph: string;
  role: string;
  label: string;
}

/** The presentation of *state* of *machine*; an unknown state is shown as
 * itself, neutral, rather than guessed into a class. */
export function present(machine: string, state: string): Look {
  const cls = entry(PRESENTATION, machine, state);
  if (!cls) return { cls: 'neutral', glyph: '?', role: 'text-2', label: state };
  const c = CLASSES[cls];
  return { cls, glyph: c.glyph, role: c.role, label: entry(LABELS, machine, state) ?? state };
}

/** What a state badge renders: the glyph is decoration (hidden from assistive
 * technology), the label is the information — never a glyph alone (§17). */
export function badge(machine: string, state: string): { glyph: string; label: string; role: string; cls: string } {
  const l = present(machine, state);
  return { glyph: l.glyph, label: l.label || state, role: l.role, cls: l.cls };
}

/** A mission is Done only when COMPLETED — verified and reviewed (P13). */
export const isDone = (machine: string, state: string) => present(machine, state).cls === 'done';

// ── presence (P15 §5): transport observation, never a person ──

export type PresenceState = 'connected' | 'recent' | 'absent' | 'revoked';

export function presenceLabel(p: { state: PresenceState; connections: number }): string {
  switch (p.state) {
    case 'connected':
      return `connected (${p.connections} ${p.connections === 1 ? 'stream' : 'streams'})`;
    case 'recent':
      return 'seen in the last minute';
    case 'absent':
      return 'not connected';
    case 'revoked':
      return 'revoked';
    default:
      return 'presence unknown';
  }
}

// ── resources: harness, model and account are three things (§6.4) ──

export interface ResourceField {
  key: 'harness' | 'model' | 'account' | 'effort';
  label: string;
  value: string;
}

/** The resource fields of an execution, route decision or session — each one
 * labelled on its own, never merged into one "model" string. A missing value
 * is shown as missing, not borrowed from another field. */
export function resourceLine(r: {
  harness_id?: unknown;
  model?: unknown;
  account_id?: unknown;
  effort?: unknown;
}): ResourceField[] {
  const v = (x: unknown) => (typeof x === 'string' && x ? x : '—');
  const out: ResourceField[] = [
    { key: 'harness', label: 'Harness', value: v(r.harness_id) },
    { key: 'model', label: 'Model', value: v(r.model) },
    { key: 'account', label: 'Account', value: v(r.account_id) },
  ];
  if (typeof r.effort === 'string' && r.effort) out.push({ key: 'effort', label: 'Effort', value: r.effort });
  return out;
}

// ── the mission status line (§6.1): derived from rows only ──

export interface StatusInputs {
  state: string;
  planning_blocked?: Record<string, unknown> | null;
  pending_approval?: { kind: string; expires_at?: string } | null;
  plan_version?: number | null;
  tasks?: { key: string; title: string; state: string }[];
}

// Core's planning questions are text; anything else in that field is not a question
const questionsOf = (q: unknown): string[] => (Array.isArray(q) ? q.filter((x): x is string => typeof x === 'string') : []);

export function statusLine(m: StatusInputs): string {
  const tasks = Array.isArray(m.tasks) ? m.tasks : [];
  if (m.state === 'APPROVAL_REQUIRED' && m.pending_approval) {
    return m.pending_approval.kind === 'plan'
      ? `Waiting: approve plan v${m.plan_version ?? '?'}`
      : `Waiting: approve a ${m.pending_approval.kind} step`;
  }
  const pb = m.planning_blocked;
  if (pb && typeof pb === 'object') {
    const qs = questionsOf(pb.questions);
    if (pb.kind === 'policy') return 'Blocked: the policy denies this plan';
    if (qs.length) return `Waiting: ${qs[0]}`;
    return `Waiting: planning needs your answer (${String(pb.kind)})`;
  }
  const running = tasks.filter((t) => t.state === 'RUNNING' || t.state === 'ROUTING');
  if (m.state === 'EXECUTING' && running.length) {
    const done = tasks.filter((t) => t.state === 'SUCCEEDED' || t.state === 'SKIPPED').length;
    return `${running[0].title} · ${done} of ${tasks.length} tasks done`;
  }
  return ''; // nothing beyond what the state badge already says
}

/** Why a blocked mission is blocked, from its events, newest first: the mission's row does not say. */
export function blockedReason(events: readonly { type: string; payload: Record<string, unknown> }[]): string {
  const why = events.find((e) => e.type === 'mission.state_changed' && e.payload.to === 'BLOCKED')?.payload.reason;
  return typeof why === 'string' ? why : '';
}

// ── why is this in the state it is in? (§6.3) ──

export interface Why {
  text: string;
  source: string; // which row said so
}

/** The recorded reasons for a mission's state, most specific first; when no
 * row explains it, it says so instead of guessing. */
export function explainState(x: {
  mission: { state: string; planning_blocked?: Record<string, unknown> | null };
  approval?: { kind: string; state: string; expires_at?: string; eligible?: boolean; eligible_why?: string | null } | null;
  policy?: { decision: string; reason: string } | null;
  route?: { result?: string | null; explanation?: string; unblock_at?: string | null } | null;
  execution?: { state: string; stop_reason?: string | null; exit_reason?: string | null } | null;
  verification?: { state: string; checks?: { name: string; result: string }[] } | null;
  review?: { state: string; verdict?: string | null } | null;
}): Why[] {
  const out: Why[] = [];
  // a settled mission is explained by its own state, not by what ran after it
  if (x.mission.state === 'COMPLETED')
    return [{ text: 'Completed: its result was verified, and a review accepted it.', source: 'mission.state' }];
  if (x.mission.state === 'CANCELLED') return [{ text: 'Cancelled.', source: 'mission.state' }];
  const pb = x.mission.planning_blocked;
  if (pb) {
    const qs = questionsOf(pb.questions);
    out.push({
      text: pb.kind === 'policy' ? 'The policy denies this plan.' : qs.length ? `Planning asks: ${qs.join('; ')}` : `Planning is blocked (${String(pb.kind)}).`,
      source: 'mission.planning_blocked',
    });
  }
  if (x.approval && x.approval.state === 'PENDING') {
    const until = x.approval.expires_at ? ` until ${x.approval.expires_at}` : '';
    out.push({ text: `A ${x.approval.kind} approval waits for you${until}.`, source: 'approval' });
    if (x.approval.eligible === false && x.approval.eligible_why)
      out.push({ text: `It cannot be decided now: ${x.approval.eligible_why}.`, source: 'approval.eligible_why' });
  }
  if (x.policy && x.policy.decision === 'DENY') out.push({ text: `Policy: ${x.policy.reason}`, source: 'policy_decision' });
  if (x.route && (x.route.result === 'blocked' || x.route.result === 'ask')) {
    const when = x.route.unblock_at ? ` (retry after ${x.route.unblock_at})` : '';
    out.push({ text: `Routing: ${x.route.explanation ?? x.route.result}${when}`, source: 'route_decision' });
  }
  if (x.execution) {
    const r = x.execution.stop_reason || x.execution.exit_reason;
    if (r) out.push({ text: `The last execution ${present('execution', x.execution.state).label.toLowerCase()}: ${r}.`, source: 'execution' });
  }
  if (x.verification && x.verification.state !== 'PASSED') {
    const failed = (x.verification.checks ?? []).filter((c) => !['pass', 'skip'].includes(c.result)).map((c) => c.name);
    out.push({
      text: `Verification: ${present('verification', x.verification.state).label}${failed.length ? ` (${failed.join(', ')})` : ''}.`,
      source: 'verification',
    });
  }
  if (x.review && x.review.state !== 'ACCEPTED' && x.review.verdict)
    out.push({ text: `Review verdict: ${x.review.verdict}.`, source: 'review' });
  if (!out.length) out.push({ text: 'No recorded reason.', source: 'none' });
  return out;
}

// ── time, for display only ──

// a stamp without a zone designator (upper-case Z or ±HH:MM, Q380) is unknown: a bare Date.parse would read it as browser-local time
const epochOf = (iso: string) => (/(Z|[+-]\d{2}:\d{2})$/.test(iso) ? Date.parse(iso) : NaN);

export function ago(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return '—';
  const s = Math.round((now - epochOf(iso)) / 1000);
  if (Number.isNaN(s)) return '—';
  if (s < 0) return `in ${fmt(-s)}`;
  return s < 45 ? 'just now' : `${fmt(s)} ago`;
}

function fmt(s: number): string {
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min`;
  if (s < 86400) return `${Math.round(s / 3600)} h`;
  return `${Math.round(s / 86400)} d`;
}

// ── Health and Attention labels (P21 D2, D12) ──

const KIND_LABEL: Record<string, string> = {
  approval: 'Approval',
  verification: 'Waiting for your acceptance',
  mission: 'Planning asks you',
  knowledge: 'Knowledge proposal',
  drift: 'Architecture drift',
  automation: 'Automation suspended',
  account: 'Account needs signing in',
};

/** A reason that changes what the item is (P21 D12): an account a provider
 * limited or the breaker stopped, a mission that no resource can run. */
const REASON_LABEL: Record<string, string> = {
  'account.limited': 'Account at its usage limit',
  'account.degraded': 'Account failing',
  'account.open': 'Account stopped after repeated errors',
  'mission.policy': 'The policy denies this plan',
  'mission.denial_limit': 'Paused after repeated refusals',
  'mission.no_resource': 'No resource can run this mission',
  'mission.cancelled_tasks': 'Accept the result without cancelled tasks?',
  'mission.all_cancelled': 'Every task was cancelled',
  'mission.task_cancelled': 'Blocked after a task was cancelled',
  'mission.review_stopped': 'The model review stopped: you decide',
  'mission.objections_unconfirmed': 'No objection confirmed: you decide',
  'mission.review_rejected': 'The review rejected the result: you decide',
  'mission.stopped': 'Stopped: resume or cancel',
  'mission.estopped': 'Stopped by the emergency stop',
  'mission.replans_spent': 'No replan left: resume or cancel',
};

export const attentionLabel = (i: { kind: string; reason_code: string }) =>
  REASON_LABEL[`${i.kind}.${i.reason_code}`] ?? own(KIND_LABEL, i.kind) ?? i.kind;

/** A figure Core could not measure is unknown, never 0 (ADR-0048 D-25.3). */
export const known = (v: number | null, show: (n: number) => string) => (v === null ? 'unknown' : show(v));
export const pct = (n: number) => `${Math.round(n * 100)}%`;
/** A limited account's reset: "resets in 5 min", or "reset due" once the instant has passed
 * while Core still reports LIMITED (the reset worker has not run yet). */
export const resetText = (until: string, now = Date.now()) => {
  const t = epochOf(until);
  if (Number.isNaN(t)) return 'reset time unknown';
  return t <= now ? 'reset due' : `resets ${ago(until, now)}`;
};
/** The class a picker shows: the chosen one while the list still has it, else its first entry. */
export const selectedClass = (list: readonly string[], cls: string) => (list.includes(cls) ? cls : (list[0] ?? ''));
export const spanText = (s: number) => (s < 3600 ? `${Math.max(1, Math.round(s / 60))} min` : `${(s / 3600).toFixed(1)} h`);

// ── plain language: a value as words, an identifier behind Details (R1, rulebook §15) ──

const MENTION = new RegExp(`\\b(${Object.keys(ID_KINDS).join('|')})_[0-9A-HJKMNP-TV-Z]{26}\\b`, 'g');

export type Piece = string | { kind: string; id: string };

/** Core's own sentences sometimes name an object by its id ("plan v1 approved
 * (approval apr_…)"). Split such a sentence into its words and the objects it
 * names, so each is shown as that object and never as its id; the kind word
 * the sentence already put before the id is not said twice. */
export function mentions(text: string): Piece[] {
  const out: Piece[] = [];
  let last = 0;
  for (const m of text.matchAll(MENTION)) {
    const kind = ID_KINDS[m[1]];
    let before = text.slice(last, m.index);
    const word = kind.replace(/_/g, ' ') + ' ';
    if (before.toLowerCase().endsWith(word)) before = before.slice(0, -word.length);
    if (before) out.push(before);
    out.push({ kind, id: m[0] });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** A field name as words: `as_of_seq` → `As of seq`. */
export const words = (k: string) => (k.charAt(0).toUpperCase() + k.slice(1)).replace(/_/g, ' ');

/** Fields that hold an identifier, a digest, a git revision or a filesystem path: they belong in
 * Details, never in the default view. Read by NAME, so a value that merely
 * looks like an id is not guessed at. */
const TECH = /(^|_)(id|ids|digest|hash|sha|sha256)$|^(revision|last_revision|evaluated_against|policy_version|instance|home_ref|integration_branch|integration_head|path|paths|root_paths|cwd)$/;

const scalar = (v: unknown) => v === null || ['string', 'number', 'boolean', 'undefined'].includes(typeof v);

/** Split a row Core returned into what a person reads and its identifiers,
 * each labelled by where it sits (`Subject · id`). Nothing is dropped: every
 * technical scalar comes back as a Details row. */
export function technical(v: unknown, at = ''): [unknown, [string, string][]] {
  const label = (k: string) => (at ? `${at} · ${words(k).toLowerCase()}` : words(k));
  if (Array.isArray(v)) {
    const tech: [string, string][] = [];
    const clean = v.map((x, i) => {
      const [c, t] = technical(x, `${at || 'Item'} ${i + 1}`);
      tech.push(...t);
      return c;
    });
    return [clean, tech];
  }
  if (v && typeof v === 'object') {
    const out: Record<string, unknown> = {};
    const tech: [string, string][] = [];
    for (const [k, x] of Object.entries(v)) {
      if (TECH.test(k) && (scalar(x) || (Array.isArray(x) && x.every(scalar)))) {
        if (x !== null && x !== undefined && x !== '' && !(Array.isArray(x) && !x.length)) tech.push([label(k), Array.isArray(x) ? x.join(', ') : String(x)]);
      } else {
        const [c, t] = technical(x, label(k));
        out[k] = c;
        tech.push(...t);
      }
    }
    return [out, tech];
  }
  return [v, []];
}

/** A value on one line: scalars as themselves, lists joined, objects as
 * `Key value` pairs — never JSON. */
export function inline(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—';
  if (Array.isArray(v)) return v.length ? v.map(inline).join(', ') : '—';
  if (typeof v === 'object') return Object.entries(v).map(([k, x]) => `${words(k)} ${inline(x)}`).join(' · ') || '—';
  return String(v);
}

type Test = string | number | boolean | null | { glob?: string; not_glob?: string };

const test = (k: string, t: Test) =>
  t && typeof t === 'object'
    ? 'glob' in t
      ? `${words(k).toLowerCase()} matches ${t.glob}`
      : `${words(k).toLowerCase()} does not match ${t.not_glob}`
    : `${words(k).toLowerCase()} is ${String(t)}`;

const UNIT: Record<string, string> = { s: 'second', m: 'minute', h: 'hour', d: 'day' };

/** A schedule's period (`15m`, `2h`, `1d`: P21 D9) in words: "15 minutes", "hour". */
export function everyText(every: unknown): string {
  const m = /^(\d+)([smhd])$/.exec(String(every ?? ''));
  if (!m) return String(every ?? '—');
  const n = Number(m[1]);
  return n === 1 ? UNIT[m[2]] : `${n} ${UNIT[m[2]]}s`;
}

/** An automation trigger (p14 §L: `{kind: 'event', type, where}`, or P21's
 * `{kind: 'schedule', every}`) in words. */
export function triggerText(t: { kind?: unknown; every?: unknown; type?: unknown; where?: Record<string, Test> | null }): string {
  if (t.kind === 'schedule') return `Every ${everyText(t.every)}`;
  const where = Object.entries(t.where ?? {}).map(([k, v]) => test(k, v));
  return `When a ${String(t.type ?? 'recorded')} event happens${where.length ? `, where ${where.join(' and ')}` : ''}`;
}

/** What an automation asks for (`{title, objective, success_criteria}`) in words. */
export function templateText(t: { title?: unknown; objective?: unknown; success_criteria?: unknown[] }): string {
  const n = (t.success_criteria ?? []).length;
  return `Start a mission “${String(t.title ?? '')}”: ${String(t.objective ?? '')}${n ? ` (${n} success ${n === 1 ? 'criterion' : 'criteria'})` : ''}`;
}

/** What a person typed for a new scheduled automation (fyq1793). */
export interface AutomationDraft { name: string; project: string; count: string; unit: 's' | 'm' | 'h' | 'd' | string; title: string; objective: string; criteria: string }

/** The create command a draft stands for, and why it cannot be sent yet: Core's
 * period bounds (matcher.py: a minute to 7 days). Core judges the rest. */
export function automationForm(d: AutomationDraft) {
  const count = d.count.trim();
  const seconds = /^[0-9]{1,6}$/.test(count) ? Number(count) * (own({ m: 60, h: 3600, d: 86400 }, d.unit) ?? 0) : 0;
  const [name, title, objective] = [d.name.trim(), d.title.trim(), d.objective.trim()];
  const why = !name ? 'Give the automation a name.'
    : seconds < 60 || seconds > 7 * 86400 ? 'How often is a whole number of minutes, hours or days: from 1 minute to 7 days.'
    : !title ? 'Give the mission a title.'
    : !objective ? 'Say what the mission should do.'
    : null;
  return {
    why,
    body: {
      name,
      project_id: d.project || null,
      trigger: { kind: 'schedule', every: `${Number(count)}${d.unit}` },
      template: { title, objective, success_criteria: d.criteria.split('\n').map((x) => x.trim()).filter(Boolean).map((text) => ({ text, check: 'human' })) },
    },
  };
}

const times = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`;

/** Core's simulate answer in words. `refused` and a hit's `denied` are Core's. */
export function simulationText(s: { days: number; examined?: number; scheduled?: number; refused?: unknown; matched: Record<string, unknown>[] }): string[] {
  if (s.refused) return [`Core could not try it: ${String(s.refused)}`, 'Nothing was started.'];
  const tail = 'Nothing was started. The depth and hourly limits are not tried.';
  if (typeof s.scheduled === 'number') return [`If it had been on for the last ${s.days} days it would have come due ${times(s.scheduled, 'time')}.`, tail];
  const n = s.matched.length;
  if (!n) return [`In the last ${s.days} days it would have fired on no event (${s.examined ?? 0} of that type looked at).`, tail];
  // 1000 is Core's cap on the hits it returns (outbox.MAX_LIMIT)
  const head = `In the last ${s.days} days it would have fired on ${n >= 1000 ? 'at least ' : ''}${n} of ${times(s.examined ?? n, 'event')}:`;
  const rows = s.matched.slice(0, 20).map((m) => {
    const x = (m.subject ?? {}) as { kind?: unknown; id?: unknown };
    return `Event ${String(m.seq)} · ${String(m.at ?? '').slice(0, 10)} · ${String(x.kind ?? '?')} ${String(x.id ?? '')}${m.denied ? ' (an agent’s own run produced it: nothing would start)' : ''}`;
  });
  return [head, ...rows, ...(n > 20 ? [`…and ${n - 20} more.`] : []), tail];
}

/** Why a run fired (`{type, where: {key: {test, value}}}`, or a schedule's
 * `{schedule: {every, due_at}}`) in words. */
export function firedText(w: { type?: unknown; where?: Record<string, { test: Test; value: unknown }> | null; schedule?: { every?: unknown; due_at?: unknown } }): string {
  if (w.schedule) return `It fired on its schedule, every ${everyText(w.schedule.every)}.`;
  const seen = Object.entries(w.where ?? {}).map(([k, x]) => `${words(k).toLowerCase()} was ${inline(x.value)}`);
  return `It fired on a ${String(w.type ?? 'recorded')} event${seen.length ? `: ${seen.join(', ')}` : ''}.`;
}

/** An account's newest usage reading (`{windows, resets_at, observed_at, source}`)
 * in words; a window not reported is not shown as 0. */
export function usageText(u: { windows?: Record<string, number | null>; resets_at?: Record<string, string>; observed_at?: number | null; source?: string } | null, now = Date.now()): string {
  if (!u) return 'not observed';
  const w = Object.entries(u.windows ?? {}).map(([k, pct]) => {
    const at = own(u.resets_at ?? {}, k);
    return `${words(k).toLowerCase()} ${pct === null || pct === undefined ? 'unknown' : `${pct}%`}${at ? ` (resets ${ago(at, now)})` : ''}`;
  });
  const at = typeof u.observed_at === 'number' && Number.isFinite(u.observed_at) ? new Date(u.observed_at * 1000) : null;
  const seen = at && !Number.isNaN(at.getTime()) ? `, observed ${ago(at.toISOString(), now)}` : '';
  return `${w.join(' · ') || 'no window reported'}${seen}${u.source ? ` from ${u.source}` : ''}`;
}

/** Today's consumption of an account (ADR-0048 §3, G12): a figure not fully
 * reported is a lower bound, and nothing reported is unknown — never 0. Work
 * still in flight has not written its usage yet, so it is unknown while it runs. */
export function consumptionText(l: { tokens_today: number; cost_today: number; running: number; complete: { tokens: boolean; cost: boolean } }): string {
  const busy = l.running;
  const one = (n: number, done: boolean, say: (n: number) => string, what: string) =>
    done && !busy ? say(n) : n ? `at least ${say(n)}` : `${what} unknown${busy ? ` (${busy} running)` : ''}`;
  return `${one(l.tokens_today, l.complete.tokens, (n) => `${n.toLocaleString('en-US')} tokens`, 'tokens')} · ${one(l.cost_today, l.complete.cost, (n) => `$${n.toFixed(2)}`, 'cost')}`;
}

/** What runs on an account now (ADR-0043 §3, G8): its live work, by name. */
export function consumersText(c: { kind: string; task_key?: string | null; attempt?: number | null; purpose?: string | null }[]): string {
  if (!c.length) return 'nothing';
  return c.map((x) => (x.kind === 'own_call' ? `an own call for the ${(x.purpose ?? '').split('_').join(' ')}` : `${x.task_key} attempt ${x.attempt}`)).join('; ');
}

/** The header's count of live work: attempts are "running"; own calls are
 * counted apart, because they never animate (G8). */
export function liveCountText(live: { kind?: string }[]): string {
  const attempts = live.filter((x) => x.kind !== 'own_call').length;
  const own = live.length - attempts;
  return `${attempts} running${own ? ` · ${own} own call${own === 1 ? '' : 's'} in flight` : ''}`;
}

/** The offline header's line: the live count, then whether the emergency stop is engaged. */
export function headerLine(s: { live: { kind?: string }[]; armed: boolean }): string {
  return `${liveCountText(s.live)}${s.armed ? '' : ' · Emergency stop engaged'}`;
}

// ── the emergency stop in Control → About (P20 F7, F8) ──

/** How a press ended, for a caller that says it itself (ActionButton's
 * `report`): Core's answer; a refusal (4xx: nothing was done); a failure inside
 * Core (5xx); or no answer at all (whether Core acted is not known). */
export type Outcome =
  | { ok: true; out: unknown }
  | { ok: false; kind: 'refused' | 'failed' | 'network'; why: string };

/** Why a step-up Core will ask for cannot be answered from here yet (P9's
 * approvals, D10's re-arm): this client has no PIN, or its PIN is not 6 to 12
 * digits (the server's rule, api/auth.py). A capability Core did not name
 * blocks too: it never fails open. A local client needs no PIN. An empty proof
 * is a wrong one and counts toward the revocation (T-098). */
export function stepUpBlocked(capability: string | undefined, pin: string): string | null {
  if (capability === 'none') return 'This client has no PIN: it cannot satisfy a step-up.';
  if (capability === 'local') return null;
  if (capability !== 'pin') return 'Core has not said how this client answers a step-up yet.';
  return /^[0-9]{6,12}$/.test(pin) ? null : 'Enter this client’s PIN first (6 to 12 digits).';
}

/** Core's armed state in words; *armed* undefined is "Core cannot be reached",
 * never a guess from an older read. */
export function armedText(armed: boolean | undefined): string {
  if (armed === undefined)
    return 'Core cannot be reached, so whether it is armed is not known here. The tray’s Emergency stop and “archeus estop” work without Core.';
  return armed ? 'Armed: Archeus accepts new work.' : 'Emergency stop engaged: Archeus refuses new work until you re-arm.';
}

/** One status line for what Core answered to an emergency stop or a re-arm, in
 * the tray's words, and the armed state it describes (`when`; undefined when
 * no answer came). A line never claims more than Core said. */
export function estopSaid(act: 'estop' | 'rearm', o: Outcome): { text: string; alert: boolean; when?: boolean } {
  if (o.ok) {
    const out = (o.out ?? {}) as { stopped?: unknown[]; armed?: boolean };
    if (act === 'estop') {
      if (!Array.isArray(out.stopped))
        return { text: 'Emergency stop: Core did not report what it stopped; Core is disarmed until re-armed.', alert: true, when: out.armed };
      return { text: `Emergency stop: ${out.stopped.length} execution(s) stopped; Core is disarmed until re-armed.`, alert: false, when: out.armed };
    }
    return out.armed
      ? { text: 'Re-armed: Core accepts new work again.', alert: false, when: true }
      : { text: 'Core answered, but it is still disarmed.', alert: true, when: false };
  }
  const what = act === 'estop' ? 'nothing is confirmed stopped' : 'it stays disarmed';
  if (o.kind === 'network')
    return { text: act === 'estop'
      ? 'Core did not answer, so nothing is confirmed stopped. The tray’s Emergency stop and “archeus estop” stop without Core.'
      : 'Core did not answer, so the re-arm is not confirmed.', alert: true };
  if (o.kind === 'failed')
    return { text: `The ${act === 'estop' ? 'emergency stop' : 're-arm'} failed inside Core, so ${what}: ${o.why}`, alert: true, when: act === 'rearm' ? false : undefined };
  return { text: act === 'estop'
    ? `Core refused the emergency stop, so nothing was stopped: ${o.why}`
    : `Core refused the re-arm, so it stays disarmed: ${o.why}`, alert: true, when: act === 'rearm' ? false : true };
}

/** P20 (ADR-0049): what became of one item an execution's settings sources load. */
const INVENTORY_STATUS: Record<string, string> = {
  excluded: 'excluded',
  opted_in: 'opted in',
  not_excludable: 'loaded, not excludable',
  recorded_only: 'loaded, recorded only (fallback)',
  not_found: 'opted in, not found',
  builtin: "loaded, built into the CLI (outside Archeus's controls)",
};
const INVENTORY_TYPE: Record<string, string> = {
  hook: 'hook',
  permission: 'permission rule',
  plugin: 'plugin',
  skill: 'skill',
  mcp_server: 'MCP server',
  claude_md: 'CLAUDE.md',
  managed_settings: 'managed settings',
  unreadable: 'unreadable file',
};

type InventoryLike = {
  unavailable?: string;
  observed?: boolean;
  truncated?: boolean;
  flags?: {
    setting_sources?: string[];
    mcp_servers?: { name: string }[];
    disable_slash_commands?: boolean;
    plugin_dirs?: { name: string; path?: string | null }[];
  };
  items?: { source: string; type: string; name: string; status: string }[];
};

/** [label, text] rows of an execution's recorded inventory (ADR-0049): the
 * flags it was spawned with, then every item and what became of it. Words
 * only; what was excluded is Core's record, never decided here. */
export function inventoryLines(inv: InventoryLike | null | undefined): [string, string][] {
  if (!inv) return [['Inherited settings', 'not recorded for this execution']];
  if (inv.unavailable) return [['Inherited settings', inv.unavailable]];
  const f = inv.flags ?? {};
  const names = (xs: string[]) => xs.join(', ') || 'none';
  const rows: [string, string][] = [
    ['Settings sources loaded', names(f.setting_sources ?? [])],
    ['MCP servers', 'only the opted in: ' + names((f.mcp_servers ?? []).map((s) => s.name))],
    ['Skills', f.disable_slash_commands ? 'disabled' : 'enabled: a skill is opted in'],
    ['Plugins for this session', names((f.plugin_dirs ?? []).filter((d) => d.path).map((d) => d.name))],
    ['Observed on a real run', inv.observed ? 'yes' : 'no: predicted before the spawn'],
  ];
  for (const i of inv.items ?? [])
    rows.push([`${own(INVENTORY_TYPE, i.type) ?? i.type} (${i.source})`, `${i.name}: ${own(INVENTORY_STATUS, i.status) ?? i.status}`]);
  if (inv.truncated) rows.push(['More', 'the record was cut; not every item is listed']);
  return rows;
}

/** One thing an approval covers: beside the class and target, all else its action hash is bound to. */
export type Asked = { task?: string | null; title?: string | null; class: string | null; target?: string | null; paths?: string[] | null; decision: string; why?: string; command?: string | null; branch?: string | null; environment?: string | null; diff_hash?: string | null };

export function exactly(w: Asked): [string, string][] {
  return ([['Command', w.command], ['Branch', w.branch], ['Environment', w.environment], ['Diff hash', w.diff_hash], ['Paths', w.target && w.paths?.join(', ')]] as const).filter((x): x is [typeof x[0], string] => !!x[1]);
}

/** What a verification waiting for the user asks: why, and the criteria (index not null) still
 * undecided. Core gives a reason only when the task changed what decides its checks. */
export function humanAsk(reason: unknown, criteria?: Record<string, unknown>[] | null) {
  const open = (criteria ?? []).filter((c) => c.index != null && c.result === 'unknown').map((c) => String(c.text));
  if (typeof reason !== 'string' || !reason) return { why: 'Nothing deterministic could check this: it waits for you to say whether it passed.', lead: 'It asks you to judge:', open };
  return { why: reason, lead: 'It also asks you to judge:', open };
}
