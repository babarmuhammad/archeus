// Control (p16-design-gate §6.11, §6.12, §6.9): how much Archeus may do and
// with what. Every change is an admin command Core judges; nothing here
// evaluates a policy, orders a route or starts a session by itself.
import { useEffect, useId, useRef, useState } from 'react';
import {
  paths,
  api,
  type Account,
  type AccountList,
  type Attention,
  type Automation,
  type AutomationList,
  type AutomationSimulation,
  type CreateRuleRequest,
  type DeviceList,
  type Health,
  type HarnessList,
  type MetricsDaily,
  type MissionList,
  type ModelList,
  type PairingCode,
  type ProjectList,
  type Policies,
  type RouteDecisionList,
  type Session,
  type SessionBrief,
  type SessionList,
  type Simulation,
  type Sync,
  type SignInOpened,
  type UpdateList,
} from '../api/generated.ts';
import { clearToken } from '../api/transport.ts';
import { store, useConn, useRead, type Snapshot } from '../data/cache.ts';
import { canCommand } from '../data/connection.ts';
import { motionMode, tupleKey, type MotionPref } from '../data/commands.ts';
import { send } from '../data/core.ts';
import { CONTROL_SECTIONS, INSPECTOR_TABS, TAB_LABEL, href, objectHref } from '../nav/destinations.ts';
import { ONLY_ENTRY, SavedFiles, SessionCuration, StartMission, Transcript, sessionTitle } from './SessionRecord.tsx';
import { LaunchFailure, NewSession, SessionState } from './NewSession.tsx';
import { modeName, offeredModes } from '../state/newsession.ts';
import { atFilters, FILTERS, filtering, findSessions, missionChoices, PAGE, readFilters, STATE_CHOICES, writeFilters, type Filters } from '../state/sessions.ts';
import { scheduleRows } from '../state/now.ts';
import { browserStorage, notifyState, notifyWanted, setNotifyWanted, type NotifyState } from '../state/notify.ts';
import { accountAdded, accountForm, automationForm, simulationText, offers, ago, armedText, attentionLabel, consumersText, consumptionText, estopSaid, known, pct, presenceLabel, ruleForm, ruleLimits, type RuleDraft, selectedClass, spanText, stepUpBlocked, templateText, triggerText, usageText } from '../state/present.ts';
import { BUDGETS, draftBudgets, lastUse, policyProblem, unusedRules, type PolicyDraft } from '../state/policy.ts';
import { byTool, catalogueNote, offerWords } from '../state/models.ts';
import { LINK, MACHINE } from './Attention.tsx';
import { DiskCleanup } from './DiskCleanup.tsx';
import { ToolSetup } from './ToolSetup.tsx';
import { own } from '../state/own.ts';
import { QR } from '../components/QR.tsx';
import { Instructions } from './Instructions.tsx';
import { Loadables } from './Loadables.tsx';
import { Logs } from './Logs.tsx';
import { Usage } from './Usage.tsx';
import { Help } from './Help.tsx';
import { OutsideSessions } from './OutsideSessions.tsx';
import { Relations } from '../components/Relations.tsx';
import { ActionButton, Changed, Details, Empty, Fresh, KV, Loadable, Prose, RefLabel, Resources, Section, StateBadge, Tabs, thread, useChanged, useMe } from '../components/ui.tsx';

export function ControlView({ section, query }: { section: string; query?: string }) {
  const cur = CONTROL_SECTIONS.find((s) => s.id === section)?.id ?? 'autonomy';
  return (
    <div className="view">
      <h1 tabIndex={-1}>Control</h1>
      <nav aria-label="Control sections" className="subnav">
        {CONTROL_SECTIONS.map((s) => (
          <a key={s.id} href={href({ view: 'control', section: s.id })} aria-current={s.id === cur ? 'page' : undefined}>
            {s.label}
          </a>
        ))}
      </nav>
      {cur === 'autonomy' && <Autonomy />}
      {cur === 'automations' && <Automations />}
      {cur === 'resources' && <ResourcesSection />}
      {cur === 'sessions' && <Sessions query={query} />}
      {cur === 'devices' && <Devices />}
      {cur === 'instructions' && <Instructions />}
      {cur === 'usage' && <Usage />}
      {cur === 'logs' && <Logs />}
      {cur === 'appearance' && <Appearance />}
      {cur === 'help' && <Help />}
      {cur === 'about' && <About />}
    </div>
  );
}

// ── autonomy: the policy as it is, and a way to ask "what would happen" ──

/** The action classes are Core's: every profile names each one (P19 B6 added `mission.start`). */
const classesOf = (p: Policies | undefined) => Object.keys(Object.values(p?.profiles ?? {})[0] ?? {});

function Autonomy() {
  const s = useRead<Policies>(paths.getPolicies());
  const changed = useChanged();
  return (
    <Loadable snap={s} what="the policy">
      {(p) => (
        <>
          <Section title="Your default profile" actions={<Fresh snap={s} />}>
            <p>
              <strong>{p.user_profile}</strong>
            </p>
            <Details rows={[['Policy version (digest)', p.policy_version]]} />
            <div className="row">
              {(['careful', 'standard', 'autonomous'] as const).map((name) => (
                <ActionButton
                  key={name}
                  label={`Use ${name}`}
                  scope="admin"
                  disabled={p.user_profile === name ? 'This is the profile in force.' : null}
                  stepUp run={(key, pin) => api.setProfile(send(), { scope: 'user', profile: name, idempotency_key: key, step_up: pin })}
                  reread={[paths.getPolicies()]}
                />
              ))}
            </div>
            <table className="grid">
              <caption className="sr">What each profile decides per action class</caption>
              <thead>
                <tr>
                  <th scope="col">Action class</th>
                  {Object.keys(p.profiles).map((n) => (
                    <th key={n} scope="col">
                      {n}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {classesOf(p).map((c) => (
                  <tr key={c}>
                    <th scope="row" className="mono">
                      {c}
                    </th>
                    {Object.entries(p.profiles).map(([n, table]) => (
                      <td key={n}>{String(((table as Record<string, { decision?: string }>)[c] ?? {}).decision ?? '—')}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </Section>
          <Section title={`Your rules · ${p.rules.length}`}>
            {p.rules.length ? (
              <ul className="list">
                {p.rules.map((r) => (
                  <li key={r.id} data-rule={r.id} data-inactive={r.retired_at ? '' : undefined} {...thread(changed('policy_rule', r.id))}>
                    <Changed on={changed('policy_rule', r.id)} />
                    <span className="mono">{r.scope_level}</span>
                    {r.scope_level === 'PROJECT' || r.scope_level === 'MISSION' ? <> <RefLabel kind={r.scope_level.toLowerCase()} id={String(r.scope_ref)} /></> : null}
                    {' '}· {r.action_class} → <strong>{r.decision}</strong> {ruleLimits(r) ? <span className="hint">{ruleLimits(r)}</span> : null} {r.locked ? <span className="tag">locked</span> : null} {r.retired_at ? <span className="tag">retired</span> : null}
                    {!r.retired_at ? <ActionButton label="Retire" scope="admin" stepUp run={(key, pin) => api.retireRule(send(), r.id, { idempotency_key: key, step_up: pin })} reread={[paths.getPolicies()]} /> : null}
                  </li>
                ))}
              </ul>
            ) : (
              <Empty>No rule of your own: the profile decides.</Empty>
            )}
          </Section>
          <AddRule classes={classesOf(p)} version={p.policy_version} />
          <UnusedRules rules={p.rules} />
          <Simulate />
        </>
      )}
    </Loadable>
  );
}

const DECISION_WORDS = [['ASK', 'Ask me'], ['DENY', 'Deny'], ['ALLOW', 'Allow'], ['LIMIT', 'Allow within a limit']] as const;

/** A rule of the person's own (p16 Autonomy): tried with the route's extra rule, and saved
 * only for the draft that was tried. */
function AddRule({ classes, version }: { classes: string[]; version: string }) {
  const projects = (useRead<ProjectList>(paths.listProjects()).data?.projects ?? []).filter((x) => !x.hidden_at);
  const missions = useRead<MissionList>(paths.listMissions()).data?.missions ?? [];
  const [d, setD] = useState<RuleDraft>({ where: 'all', ref: '', cls: 'git_push', decision: 'ASK', limit: 'branches', patterns: '', outside: 'ASK', expires: '', example: '' });
  const [tried, setTried] = useState<{ key: string; got: Simulation } | null>(null);
  const today = new Date().toISOString().slice(0, 10);
  const draft = { ...d, cls: selectedClass(classes, d.cls) };
  const form = ruleForm(draft, today, missions);
  const key = [...Object.values(draft), form.mission_id, version].join('\n');
  const set = (patch: Partial<RuleDraft>) => setD({ ...d, ...patch });
  const got = tried?.key === key ? tried.got : null;
  const rows = d.where === 'project' ? projects.map((x) => [x.id, x.name]) : missions.map((x) => [x.id, x.title]);
  return (
    <Section title="Add a rule">
      <form className="form" data-add-rule="" onSubmit={(e) => e.preventDefault()}>
        <label>
          Applies to
          <select value={d.where} onChange={(e) => set({ where: e.target.value as RuleDraft['where'], ref: '' })}>
            <option value="all">Everything you run</option>
            <option value="project">One project</option>
            <option value="mission">One mission</option>
          </select>
        </label>
        {d.where !== 'all' ? (
          <label>
            {d.where === 'project' ? 'Project' : 'Mission'}
            <select value={d.ref} onChange={(e) => set({ ref: e.target.value })}>
              <option value="">Choose…</option>
              {rows.map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        <label>
          Action class
          <select value={draft.cls} onChange={(e) => set({ cls: e.target.value })}>
            {classes.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Decision
          <select value={d.decision} onChange={(e) => set({ decision: e.target.value as RuleDraft['decision'] })}>
            {DECISION_WORDS.map(([v, word]) => (
              <option key={v} value={v}>
                {word}
              </option>
            ))}
          </select>
        </label>
        {d.decision === 'LIMIT' ? (
          <>
            <label>
              Limit on
              <select value={d.limit} onChange={(e) => set({ limit: e.target.value as RuleDraft['limit'], patterns: '', example: '' })}>
                <option value="branches">git branches</option>
                <option value="paths">files in the project</option>
                <option value="hosts">web hosts</option>
                <option value="environments">environments</option>
              </select>
            </label>
            <label>
              Allowed, comma-separated (such as archeus/* or src/**)
              <input className="mono" value={d.patterns} onChange={(e) => set({ patterns: e.target.value })} />
            </label>
            <label>
              Outside the limit
              <select value={d.outside} onChange={(e) => set({ outside: e.target.value as RuleDraft['outside'] })}>
                <option value="ASK">Ask me</option>
                <option value="DENY">Deny</option>
              </select>
            </label>
            <label>
              One value to try it on
              <input className="mono" value={d.example} onChange={(e) => set({ example: e.target.value })} />
            </label>
          </>
        ) : null}
        <label>
          Expires at the end of (optional, UTC)
          <input type="date" min={today} value={d.expires} onChange={(e) => set({ expires: e.target.value })} />
        </label>
        {form.warning ? <p className="warn">{form.warning}</p> : null}
        <ActionButton
          label="Simulate"
          scope="observe"
          disabled={form.why ?? form.untried}
          sig={key}
          run={() => api.simulatePolicy(send(), { action: form.action, mission_id: form.mission_id, extra_rules: [form.rule] })}
          onDone={(out) => setTried({ key, got: out as Simulation })}
        />
        {got ? (
          <p role="status">
            With this rule the policy would decide <strong>{got.decision}</strong>: <Prose text={got.reason} /> (nothing was saved)
          </p>
        ) : null}
        {got || (form.untried && !form.why) ? (
          <ActionButton
            label="Save rule"
            scope="admin"
            kind="primary"
            sig={key}
            stepUp run={(k, pin) => api.createRule(send(), { ...form.rule, idempotency_key: k, step_up: pin } as CreateRuleRequest)}
            reread={[paths.getPolicies()]}
            onDone={() => setTried(null)}
          />
        ) : null}
      </form>
    </Section>
  );
}

/** The ALLOW rules Core calls unused (Q430), and the one action that retires those shown. */
function UnusedRules({ rules }: { rules: Policies['rules'] }) {
  const unused = unusedRules(rules);
  if (!unused.length) return null;
  return (
    <Section title={`Not used for 30 days · ${unused.length}`}>
      <ul className="list">
        {unused.map((r) => (
          <li key={r.id}>
            <span className="mono">{r.scope_level}</span> · {r.action_class} → <strong>{r.decision}</strong> · last used: {lastUse(r.last_used_at)}
          </li>
        ))}
      </ul>
      <ActionButton
        label={`Retire all ${unused.length}`}
        scope="admin"
        confirm="Retire these rules: the policy stops applying them."
        sig={unused.map((r) => r.id).join()}
        run={(key) => api.retireUnusedRules(send(), { rule_ids: unused.map((r) => r.id), idempotency_key: key })}
        reread={[paths.getPolicies()]}
      />
    </Section>
  );
}

function Simulate() {
  const policies = useRead<Policies>(paths.getPolicies());
  const [cls, setCls] = useState<string>('git_push');
  const [target, setTarget] = useState('');
  const [got, setGot] = useState<Simulation | null>(null);
  const list = classesOf(policies.data);
  const sel = selectedClass(list, cls);
  // a verdict is for the input it was asked about: one that returns after an edit is dropped
  const now = useRef('');
  now.current = `${sel}\n${target}`;
  const asked = useRef('');
  return (
    <Section title="What would happen if…">
      <form className="form" onSubmit={(e) => e.preventDefault()}>
        <label>
          Action class
          <select value={sel} onChange={(e) => { setCls(e.target.value); setGot(null); }}>
            {list.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Target (optional)
          <input value={target} onChange={(e) => { setTarget(e.target.value); setGot(null); }} className="mono" />
        </label>
        <ActionButton
          label="Simulate"
          scope="observe"
          run={() => {
            asked.current = now.current;
            return api.simulatePolicy(send(), { action: { class: sel, target: target || '(any)' } });
          }}
          onDone={(out) => {
            if (asked.current === now.current) setGot(out as Simulation);
          }}
        />
      </form>
      {got ? (
        <p role="status">
          The policy would decide <strong>{got.decision}</strong>: <Prose text={got.reason} /> (nothing was done)
        </p>
      ) : null}
    </Section>
  );
}

// ── automations (§L): rules and their runs; a run links the mission it made ──

function Automations() {
  const s = useRead<AutomationList>(paths.listAutomations());
  const changed = useChanged();
  return (
    <>
    <Loadable snap={s} what="the automations">
      {(l) =>
        l.automations.length ? (
          <>
            {l.automations.map((a) => (
              <Section key={a.id} title={a.name} actions={<StateBadge machine="automation" state={a.state} />} changed={changed('automation', a.id)}>
                <KV
                  rows={[
                    ['When', triggerText(a.trigger)],
                    ...scheduleRows(a),
                    ['Archeus will', templateText(a.template)],
                    ['Depth limit · rate limit', `${String(a.max_depth ?? '—')} · ${String(a.rate_limit ?? '—')} per hour`],
                  ]}
                />
                {a.state === 'DRAFT' ? <p className="hint">Draft: nothing happens until you turn it on.</p> : null}
                <div className="row">
                  {a.state === 'ENABLED' ? <ActionButton label="Disable" scope="admin" run={(key) => api.setAutomationState(send(), a.id, { action: 'disable', expected_version: a.version, idempotency_key: key })} reread={[paths.listAutomations()]} /> : null}
                  {['DRAFT', 'DISABLED', 'SUSPENDED'].includes(a.state) ? <ActionButton label="Enable" scope="admin" stepUp run={(key, pin) => api.setAutomationState(send(), a.id, { action: 'enable', expected_version: a.version, idempotency_key: key, step_up: pin })} reread={[paths.listAutomations(), paths.attentionItems()]} /> : null}
                  {['ENABLED', 'DISABLED'].includes(a.state) ? <ActionButton label="Archive" scope="admin" confirm="Archive this automation: it never fires again. It cannot be undone." kind="danger" run={(key) => api.setAutomationState(send(), a.id, { action: 'archive', expected_version: a.version, idempotency_key: key })} reread={[paths.listAutomations()]} /> : null}
                </div>
                {a.state !== 'ARCHIVED' ? <TryAutomation a={a} /> : null}
                <Details rows={[['Automation id', a.id], ['Project id', a.project_id]]} />
                <AutomationRuns id={a.id} />
              </Section>
            ))}
          </>
        ) : (
          <Empty>No automation yet. Create a scheduled one below.</Empty>
        )
      }
    </Loadable>
    <NewAutomation all={s.data?.automations} />
    </>
  );
}

/** What it would do, from Core's simulate route: nothing is started. */
function TryAutomation({ a }: { a: Automation }) {
  const [said, setSaid] = useState<string[] | null>(null);
  return (
    <div>
      <ActionButton label="Try it" scope="observe" run={() => api.simulateAutomation(send(), a.id)} onDone={(out) => setSaid(simulationText(out as AutomationSimulation))} />
      {said ? (
        <div role="status" data-tried="">
          {said.map((line, i) => (
            <p key={i}>{line}</p>
          ))}
        </div>
      ) : null}
    </div>
  );
}

const NO_AUTOMATION = { name: '', project: '', count: '1', unit: 'd', title: '', objective: '', criteria: '' };

/** A scheduled automation, created as Draft (fyq1793). An event trigger is the command line's. */
function NewAutomation({ all }: { all: Automation[] | undefined }) {
  const projects = (useRead<ProjectList>(paths.listProjects()).data?.projects ?? []).filter((x) => !x.hidden_at);
  const [d, setD] = useState(NO_AUTOMATION);
  const [made, setMade] = useState<string | null>(null);
  // said until it is turned on; a list not read again yet does not hold it
  const draft = made !== null && (all?.find((a) => a.id === made)?.state ?? 'DRAFT') === 'DRAFT';
  const form = automationForm(d);
  const hint = useId();
  const set = (patch: Partial<typeof NO_AUTOMATION>) => {
    setD({ ...d, ...patch });
    setMade(null);
  };
  const fields = (
    <form className="form" data-new-automation="" onSubmit={(e) => e.preventDefault()}>
      <label>
        Name
        <input value={d.name} onChange={(e) => set({ name: e.target.value })} />
      </label>
      <label>
        Project (optional)
        <select value={d.project} onChange={(e) => set({ project: e.target.value })}>
          <option value="">No project</option>
          {projects.map((x) => (
            <option key={x.id} value={x.id}>{x.name}</option>
          ))}
        </select>
      </label>
      <label>
        How often: every
        <input inputMode="numeric" aria-describedby={hint} value={d.count} onChange={(e) => set({ count: e.target.value })} />
      </label>
      <label>
        Unit
        <select value={d.unit} onChange={(e) => set({ unit: e.target.value })}>
          <option value="m">minutes</option>
          <option value="h">hours</option>
          <option value="d">days</option>
        </select>
      </label>
      <p className="hint" id={hint}>The first run is one period after you turn it on, not at a clock time.</p>
      <label>
        Mission title
        <input value={d.title} onChange={(e) => set({ title: e.target.value })} />
      </label>
      <label>
        Mission objective
        <textarea rows={3} value={d.objective} onChange={(e) => set({ objective: e.target.value })} />
      </label>
      <label>
        What must be true at the end (optional, one per line, checked by you)
        <textarea rows={3} value={d.criteria} onChange={(e) => set({ criteria: e.target.value })} />
      </label>
      <p className="hint">A trigger on an event is written with the command line (`archeus automation create`).</p>
      <ActionButton
        label="Create automation"
        scope="admin"
        kind="primary"
        disabled={form.why}
        sig={Object.values(d).join('\0')}
        stepUp run={(key, pin) => api.createAutomation(send(), { ...form.body, idempotency_key: key, step_up: pin })}
        onDone={(out) => {
          setD(NO_AUTOMATION);
          setMade((out as { id: string }).id);
        }}
        reread={[paths.listAutomations()]}
      />
    </form>
  );
  return (
    <Section title="New automation">
      {all?.length === 0 ? fields : (
        <details>
          <summary>Create a scheduled automation…</summary>
          {fields}
        </details>
      )}
      {draft ? <p role="status">Created as Draft. Nothing happens until you turn it on: press Enable.</p> : null}
    </Section>
  );
}

function AutomationRuns({ id }: { id: string }) {
  const s = useRead<{ runs?: { id: string; state: string; depth: number; reason?: string | null; mission_id?: string | null; triggering_event_seq: number }[] }>(paths.getAutomation(id));
  const runs = s.data?.runs ?? [];
  const changed = useChanged();
  return runs.length ? (
    <ul className="list">
      {runs.slice(-20).reverse().map((r) => (
        <li key={r.id} data-run={r.id} {...thread(changed('automation_run', r.id))}>
          <Changed on={changed('automation_run', r.id)} />
          <StateBadge machine="automation_run" state={r.state} /> <a href={objectHref('automation_run', r.id)}>run on event {r.triggering_event_seq}</a> · depth {r.depth}
          {r.reason ? <> · <Prose text={r.reason} /></> : ''}
          {r.mission_id ? <> · <a href={objectHref('mission', r.mission_id)}>its mission</a></> : null}
        </li>
      ))}
    </ul>
  ) : (
    <Empty>It has not fired yet.</Empty>
  );
}

// ── resources (§6.4): harness, account and model are three things ──

// ADR-0036: Core decides each offer's state; this only puts it in words, and the
// catalogue is never listed as something that can run
function Models() {
  const m = useRead<ModelList>(paths.listModels());
  return (
    <Section title="Models" actions={<Fresh snap={m} />}>
      <Loadable snap={m} what="the models">
        {(l) =>
          l.tools.length ? (
            <>
              {byTool(l).map(({ tool, offers, catalogue }) => (
                <div key={tool.harness_id} className="model-tool" data-model-tool={tool.harness_id}>
                  <h3>
                    {tool.name}
                    {tool.installed ? null : <span className="muted"> · not installed on this computer</span>}
                  </h3>
                  {offers.length ? (
                    <ul className="list">
                      {offers.map((o) => (
                        <li key={tupleKey(o.account_id, o.model_id)} data-offer={o.model_id}>
                          <strong>{o.name}</strong> · {o.account_label}
                          <br />
                          {offerWords(o)}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                  {tool.notes.map((n) => (
                    <p key={n} className="hint">
                      {n}
                    </p>
                  ))}
                  {!offers.length && !tool.notes.length ? <p className="hint">No model of {tool.name} is listed as runnable.</p> : null}
                  {catalogue.length ? (
                    <details className="details">
                      <summary>{catalogueNote(catalogue)}</summary>
                      <p>{catalogue.map((c) => c.name).join(', ')}</p>
                    </details>
                  ) : null}
                </div>
              ))}
            </>
          ) : (
            <Empty>Archeus knows of no tool that runs models.</Empty>
          )
        }
      </Loadable>
    </Section>
  );
}

function ResourcesSection() {
  const h = useRead<HarnessList>(paths.listHarnesses());
  const a = useRead<AccountList>(paths.listAccounts());
  const r = useRead<RouteDecisionList>(paths.listRouteDecisions());
  const changed = useChanged();
  return (
    <>
      <ToolSetup />
      <Section title="Harnesses" actions={<Fresh snap={h} />}>
        <Loadable snap={h} what="the harnesses">
          {(l) => (
            <table className="grid">
              <thead>
                <tr>
                  <th scope="col">Harness</th>
                  <th scope="col">Installed</th>
                  <th scope="col">Runs executions</th>
                  <th scope="col">Own calls</th>
                  <th scope="col">Policy enforcement</th>
                  <th scope="col">Models it offers</th>
                </tr>
              </thead>
              <tbody>
                {l.harnesses.map((x) => (
                  <tr key={x.id}>
                    <th scope="row" className="mono" data-harness={x.id} {...thread(changed('harness', x.id))}>
                      {x.id}
                      <Changed on={changed('harness', x.id)} />
                    </th>
                    <td>{x.installed ? 'yes' : 'no'}</td>
                    <td>{!x.execution ? 'no' : x.breaker ? `cannot start: ${x.breaker.error ?? 'no reason recorded'} (${x.breaker.state === 'open' ? `next try at ${x.breaker.until}` : 'one task may try now'})` : 'yes'}</td>
                    <td>{x.calls ? 'yes' : 'no'}</td>
                    <td>{x.enforcement ?? '—'}</td>
                    <td className="mono">{x.models.map((m) => String(m.id ?? m.model ?? '')).filter(Boolean).join(', ') || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Loadable>
      </Section>
      <Models />
      <Section title="Accounts">
        <Loadable snap={a} what="the accounts">
          {(l) => (
            <>
              {l.accounts.length ? (
                <ul className="list">
                  {l.accounts.map((x) => (
                    <li key={x.id} data-account={x.id} {...thread(changed('account', x.id))}>
                      <Changed on={changed('account', x.id)} />
                      <StateBadge machine="account_health" state={x.health} /> <strong>{x.label}</strong> · harness <span className="mono">{x.harness_id}</span> · {x.auth_kind}
                      {x.resource_policy ? (
                        <KV
                          rows={[
                            ['Priority', String(x.resource_policy.priority)],
                            ['Allocation ceiling', `${x.resource_policy.allocation_pct}% (reserve ${x.resource_policy.reserve_pct}%, own-call reserve ${x.resource_policy.brain_reserve_pct}%)`],
                            ['Fallback to it', x.resource_policy.fallback],
                            ['Latest usage', usageText(x.usage as Parameters<typeof usageText>[0])],
                            ['Running now', consumersText(x.consumers)],
                            ['Today (UTC)', consumptionText(x.ledger)],
                          ]}
                        />
                      ) : (
                        <p className="muted">No resource policy: this account stays out of routing until one is written (why_not: policy_missing).</p>
                      )}
                      {x.auth_kind === 'subscription_oauth' ? <SignIn a={x} /> : null}
                      {offers('account_health', x.health, 'relogin') ? <CheckLogin a={x} /> : null}
                      <Details rows={[['Account id', x.id]]} />
                      {x.resource_policy ? <PolicyForm a={x} /> : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty>No account registered. Archeus needs one to run a mission: add it below.</Empty>
              )}
              <AddAccount harnesses={(h.data?.harnesses ?? []).map((x) => x.id)} first={!l.accounts.length} />
            </>
          )}
        </Loadable>
      </Section>
      <Loadables />
      <Section title="Recent routing decisions">
        <Loadable snap={r} what="the route decisions">
          {(l) =>
            l.route_decisions.length ? (
              <ul className="list">
                {l.route_decisions.slice(-20).reverse().map((d) => (
                  <li key={d.id}>
                    <a href={objectHref('route_decision', d.id)}>{String(d.purpose ?? 'task')}</a> · {String(d.result ?? '—')}
                    <Resources r={d} />
                  </li>
                ))}
              </ul>
            ) : (
              <Empty>Nothing was routed yet.</Empty>
            )
          }
        </Loadable>
      </Section>
    </>
  );
}

/** The tool's own sign-in in a window on the computer running Archeus (Q500). */
function SignIn({ a }: { a: Account }) {
  const { me, local } = useMe();
  const [said, setSaid] = useState('');
  useEffect(() => setSaid(''), [a.health]); // the account changed since that press
  if (!me) return null;
  if (!local) return <p className="hint">Sign in on the computer running Archeus: its window opens there.</p>;
  return (
    <>
      <ActionButton label="Sign in" scope="admin" run={() => { setSaid(''); return api.signInAccount(send(), a.id, {}); }} onDone={(out) => setSaid((out as SignInOpened).text)} />
      {said ? <p role="status">{said}</p> : null}
    </>
  );
}

/** An account whose login was not found: log in to its folder, then ask Core to look again. */
function CheckLogin({ a }: { a: Account }) {
  const [still, setStill] = useState(false);
  const { local } = useMe();
  return (
    <>
      <p className="hint">
        No login was found. {local && a.auth_kind === 'subscription_oauth' ? 'Press Sign in, then check again.' : 'Log in to this account’s folder, then check again.'}
        {a.harness_id === 'pi' ? ' A pi account is found only if it has a folder of its own.' : null}
      </p>
      <ActionButton
        label="Check login again"
        scope="admin"
        run={(key) => api.setAccountState(send(), a.id, { enabled: true, expected_version: a.version, idempotency_key: key })}
        onDone={(out) => setStill((out as Account).health === 'UNAUTHENTICATED')}
        reread={[paths.listAccounts(), paths.listRouteDecisions(), paths.attentionItems()]}
      />
      {still ? <p role="status">Checked again: still no login found.</p> : null}
    </>
  );
}

/** Register an account (POST /v1/accounts, this computer only) and say what Core's login
 * check found. Open while there is none, since no mission runs without one. */
function AddAccount({ harnesses, first }: { harnesses: string[]; first: boolean }) {
  const { local } = useMe();
  const [chosen, setHarness] = useState('');
  const [label, setLabel] = useState('');
  const [kind, setKind] = useState<Account['auth_kind']>('subscription_oauth');
  const [folder, setFolder] = useState('');
  const [added, setAdded] = useState<{ text: string; steps: string[] } | null>(null);
  const harness = chosen || harnesses[0] || '';
  const said = accountForm(harness, kind, folder.trim());
  const form = (
    <form className="form" onSubmit={(e) => e.preventDefault()}>
      <label>
        Harness — the CLI this account belongs to
        <select value={harness} onChange={(e) => setHarness(e.target.value)}>
          {harnesses.map((x) => (
            <option key={x} value={x}>{x}</option>
          ))}
        </select>
      </label>
      <label>
        Name for this account
        <input value={label} onChange={(e) => setLabel(e.target.value)} />
      </label>
      <label>
        How it logs in
        <select value={kind} onChange={(e) => setKind(e.target.value as Account['auth_kind'])}>
          <option value="subscription_oauth">Subscription sign-in</option>
          <option value="api_key">API key</option>
          <option value="provider_proxy">Provider proxy</option>
        </select>
      </label>
      {said.note ? <p className="hint">{said.note}</p> : null}
      <label>
        Login folder
        <input value={folder} spellCheck={false} autoCapitalize="off" onChange={(e) => setFolder(e.target.value)} />
      </label>
      <p className="hint">{said.hint}</p>
      <ActionButton
        label="Add account"
        scope="admin"
        kind="primary"
        disabled={!local ? 'An account can only be added on the computer running Archeus.' : !harness ? 'Core has not listed its harnesses yet.' : !label.trim() ? 'Give the account a name.' : said.why}
        sig={[harness, label, kind, folder].join('\n')}
        run={(key) => api.registerAccount(send(), { harness_id: harness, label: label.trim(), auth_kind: kind, home_ref: folder.trim() || null, idempotency_key: key })}
        onDone={(out) => {
          setAdded(accountAdded(harness, kind, (out as Account).health, folder.trim()));
          setLabel('');
          setFolder('');
        }}
        reread={[paths.listAccounts(), paths.listRouteDecisions(), paths.attentionItems()]}
      />
    </form>
  );
  return (
    <>
      {first ? form : (
        <details data-add-account="">
          <summary>Add another account…</summary>
          {form}
        </details>
      )}
      {added ? (
        <div role="status">
          <p>{added.text}</p>
          {added.steps.map((s, i) => (
            // the last step is prose; the ones before it are commands
            <p key={s} className={i < added.steps.length - 1 ? 'mono break' : undefined}>{s}</p>
          ))}
        </div>
      ) : null}
    </>
  );
}

/** An account's resource policy as a form (rulebook §43; D-7, §46.1): the
 * fields Core's existing `POST /v1/resource-policies/{id}` takes — priority,
 * allocation ceiling, the two reserves, fallback, the three budgets and the
 * projects it may or may not serve. Admin scope. A ceiling, never a quota
 * Archeus must spend. P22 adds the rest of ADR-0041's fields. */
function PolicyForm({ a }: { a: Account }) {
  const p = a.resource_policy as NonNullable<Account['resource_policy']> & { project_allow?: string[]; project_deny?: string[] };
  const budgets = (p.budgets ?? {}) as Record<string, number>;
  const projects = useRead<ProjectList>(paths.listProjects());
  const start = (): PolicyDraft => ({
    priority: String(p.priority),
    allocation_pct: String(p.allocation_pct),
    reserve_pct: String(p.reserve_pct),
    brain_reserve_pct: String(p.brain_reserve_pct),
    tokens_per_day: budgets.tokens_per_day === undefined ? '' : String(budgets.tokens_per_day),
    cost_per_day: budgets.cost_per_day === undefined ? '' : String(budgets.cost_per_day),
    concurrency: budgets.concurrency === undefined ? '' : String(budgets.concurrency),
  });
  const [d, setD] = useState<PolicyDraft>(start);
  const [fallback, setFallback] = useState(p.fallback);
  const [allow, setAllow] = useState<string[]>([...(p.project_allow ?? [])]);
  const [deny, setDeny] = useState<string[]>([...(p.project_deny ?? [])]);
  // a re-read keeps the open draft; the user decides whether to take the new policy
  const [moved, setMoved] = useState(false);
  const version = useRef(p.version);
  // the draft as the server holds it now, against the draft as typed: an own save leaves them equal
  const sameLists = (a: string[], b: string[]) => a.length === b.length && a.every((v, i) => v === b[i]);
  const sameDraft = (a: PolicyDraft, b: PolicyDraft) => (Object.keys(a) as (keyof PolicyDraft)[]).every((k) => a[k] === b[k]);
  useEffect(() => {
    if (version.current !== p.version) {
      version.current = p.version;
      setMoved(!sameDraft(start(), d) || p.fallback !== fallback || !sameLists(p.project_allow ?? [], allow) || !sameLists(p.project_deny ?? [], deny));
    }
  }, [p.version]);
  const reload = () => {
    setD(start());
    setFallback(p.fallback);
    setAllow([...(p.project_allow ?? [])]);
    setDeny([...(p.project_deny ?? [])]);
    setMoved(false);
  };
  const num = (k: keyof PolicyDraft, label: string, hint?: string) => (
    <label>
      {label}
      {hint ? <span className="hint"> {hint}</span> : null}
      <input type="number" inputMode="numeric" min={k === 'priority' ? undefined : 0} value={d[k]} onChange={(e) => setD({ ...d, [k]: e.target.value })} />
    </label>
  );
  // a hidden project the policy already names stays: what is saved must be on screen
  const choices = (projects.data?.projects ?? []).filter((x) => !x.hidden_at || allow.includes(x.id) || deny.includes(x.id));
  const toggle = (list: string[], set: (v: string[]) => void, id: string) => set(list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
  return (
    <details className="form policy" data-policy-form={a.id} data-version={p.version}>
      <summary>Change this account's policy…</summary>
      {moved ? (
        <p role="status">
          Heads up: the policy changed underneath you, reload? <button type="button" onClick={reload}>Reload</button>
        </p>
      ) : null}
      {num('priority', 'Priority', '— a lower number is tried first')}
      {num('allocation_pct', 'Allocation ceiling, % of the provider window', '— work starts only below it')}
      {num('reserve_pct', 'Reserve, %', '— kept free for you')}
      {num('brain_reserve_pct', "Own-call reserve, %", "— kept for Archeus's own calls")}
      <label>
        Fallback — when nothing else can run it, may work run here past the ceiling?
        <select value={fallback} onChange={(e) => setFallback(e.target.value as typeof fallback)}>
          <option value="allow">yes (allow)</option>
          <option value="ask">ask me first (ask)</option>
          <option value="deny">never (deny)</option>
        </select>
      </label>
      <fieldset>
        <legend>Budgets — blank for none</legend>
        {BUDGETS.map(([k, label]) => (
          <span key={k}>{num(k, label)}</span>
        ))}
      </fieldset>
      {choices.length ? (
        <>
          <fieldset>
            <legend>Only these projects — none ticked: any project</legend>
            {choices.map((x) => (
              <label key={x.id} className="check">
                <input type="checkbox" checked={allow.includes(x.id)} onChange={() => toggle(allow, setAllow, x.id)} /> {x.name}
              </label>
            ))}
          </fieldset>
          <fieldset>
            <legend>Never these projects</legend>
            {choices.map((x) => (
              <label key={x.id} className="check">
                <input type="checkbox" checked={deny.includes(x.id)} onChange={() => toggle(deny, setDeny, x.id)} /> {x.name}
              </label>
            ))}
          </fieldset>
        </>
      ) : null}
      <ActionButton
        label="Save policy"
        scope="admin"
        kind="primary"
        disabled={policyProblem(d)}
        stepUp run={(key, pin) =>
          api.setResourcePolicy(send(), a.id, {
            priority: Number(d.priority),
            allocation_pct: Number(d.allocation_pct),
            reserve_pct: Number(d.reserve_pct),
            brain_reserve_pct: Number(d.brain_reserve_pct),
            fallback,
            budgets: draftBudgets(d),
            project_allow: allow,
            project_deny: deny,
            expected_version: p.version,
            idempotency_key: key, step_up: pin,
          })
        }
        reread={[paths.listAccounts(), paths.listRouteDecisions()]}
      />
    </details>
  );
}

// ── sessions (P12, §6.9): infrastructure; continuity is reconstruction ──

function Sessions({ query = '' }: { query?: string }) {
  const s = useRead<SessionList>(paths.listSessions());
  const ps = useRead<ProjectList>(paths.listProjects());
  const ms = useRead<MissionList>(paths.listMissions());
  const as = useRead<AccountList>(paths.listAccounts());
  const changed = useChanged();
  const [f, setF] = useState(() => readFilters(query));
  const [shown, setShown] = useState(PAGE);
  const here = (next: Filters) => href({ view: 'control', section: 'sessions', query: writeFilters(next) });
  useEffect(() => {
    // Back, a link or a reload changed the address; an older hashchange still in the queue must not undo typing
    if (atFilters(location.hash, query)) setF(readFilters(query));
  }, [query]);
  const set = (patch: Partial<Filters>) => {
    const next = { ...f, ...patch };
    setF(next);
    setShown(PAGE);
    location.replace(here(next));
  };
  const project = (id: string) => ps.data?.projects.find((p) => p.id === id)?.name;
  const account = (id: string) => as.data?.accounts.find((a) => a.id === id)?.label;
  const names = { project, mission: (id: string) => ms.data?.missions.find((m) => m.id === id)?.title };
  const projectWord = (id: string) => (id === 'none' ? 'no project' : (project(id) ?? (ps.data ? 'a project not listed here' : '…')));
  const accountWord = (id: string) => (id === 'none' ? 'the tool’s own' : String(account(id) ?? (as.data ? 'an account not registered here' : '…')));
  const rows = (of: Session[]) => (
    <ul className="rows">
      {of.map((x) => (
        <li key={x.id} className="row-item" data-session={x.id} {...thread(changed('session', x.id))}>
          <a className="row-link" href={objectHref('session', x.id)}>
            <SessionState x={x} />
            <span className="title">{sessionTitle(x)}</span>
            <Changed on={changed('session', x.id)} />
            <span className="status">
              {projectWord(x.project_id ?? 'none')} · {x.mode} · used {ago(x.last_active_at as string | null)}
            </span>
            <Resources r={x} />
          </a>
        </li>
      ))}
    </ul>
  );
  const select = (key: keyof Filters, label: string, options: [string, string][]) => (
    <label>
      {label}
      <select value={f[key]} onChange={(e) => set({ [key]: e.target.value })}>
        <option value="">any</option>
        {options.map(([v, text]) => (
          <option key={v} value={v}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <Section title="Sessions" actions={<Fresh snap={s} />}>
      <p className="hint">A session is one provider conversation on one harness and account. It is not a mission: a mission may continue across several sessions and harnesses.</p>
      <NewSession />
      <OutsideSessions />
      <Loadable snap={s} what="the sessions">
        {(l) => {
          if (!l.sessions.length) return <Empty>No session is known to Archeus yet.</Empty>;
          // what the sessions themselves hold, plus what the address asks for
          const values = (of: (x: Session) => string, chosen: string) => [...new Set([...l.sessions.map(of), ...(chosen ? [chosen] : [])])];
          const named = (of: (x: Session) => string, chosen: string, word: (id: string) => string) =>
            values(of, chosen)
              .map((v): [string, string] => [v, word(v)])
              .sort((a, b) => a[1].localeCompare(b[1]));
          const found = findSessions(l.sessions, f, names);
          const page = found.filter((x) => !x.archived_at || f.state === 'archived');
          const archived = f.state === 'archived' ? [] : found.filter((x) => x.archived_at);
          const on = [
            f.q.trim() && `search “${f.q.trim()}”`,
            f.project && `project ${projectWord(f.project)}`,
            f.tool && `tool ${f.tool}`,
            f.account && `account ${accountWord(f.account)}`,
            f.state && `state ${STATE_CHOICES.find((c) => c[0] === f.state)?.[1] ?? f.state}`,
          ].filter(Boolean);
          return (
            <>
              <div className="form filters">
                <label>
                  Search (title, project, mission)
                  <input type="search" value={f.q} onChange={(e) => set({ q: e.target.value })} />
                </label>
                {select('project', 'Project', named((x) => x.project_id ?? 'none', f.project, projectWord))}
                {select('tool', 'Tool', named((x) => x.harness_id, f.tool, (v) => v))}
                {select('account', 'Account', named((x) => x.account_id ?? 'none', f.account, accountWord))}
                {select('state', 'State', STATE_CHOICES)}
              </div>
              {ps.error || ms.error ? <p className="warn" role="status">Project or mission names could not be read, so a search may miss them.</p> : null}
              <p className="hint" role="status" data-count="">
                {found.length} of {l.sessions.length}
              </p>
              {filtering(f) ? (
                <button type="button" className="btn secondary" onClick={() => set(FILTERS)}>
                  Clear filters
                </button>
              ) : null}
              {!found.length ? <Empty>No session matches {on.join(', ')}. “Clear filters” shows them all.</Empty> : null}
              {page.length ? rows(page.slice(0, shown)) : found.length && !filtering(f) ? <Empty>Every session is archived.</Empty> : null}
              {archived.length ? (
                <details className="details" open={filtering(f)}>
                  <summary>Archived ({archived.length})</summary>
                  {rows(archived.slice(0, shown))}
                </details>
              ) : null}
              {page.length > shown || archived.length > shown ? (
                <button type="button" className="btn secondary" onClick={() => setShown(shown + PAGE)}>
                  Show more
                </button>
              ) : null}
            </>
          );
        }}
      </Loadable>
    </Section>
  );
}

/** Which mission this session continues: said, chosen, changed or taken back.
 * Core judges every one of them. */
function SessionMission({ x }: { x: Session }) {
  const { can } = useMe();
  const ms = useRead<MissionList>(paths.listMissions());
  const [chosen, setChosen] = useState('');
  const choices = missionChoices(ms.data?.missions ?? [], x).filter((m) => m.id !== x.mission_id);
  // taking it back is one of the choices: one command, one button
  const back = !!x.mission_id;
  const picked = choices.some((m) => m.id === chosen) || (back && chosen === 'none') ? chosen : '';
  return (
    <div className="form" data-link="">
      <p>
        {x.mission_id ? (
          <>
            This session continues <a href={objectHref('mission', x.mission_id)}><RefLabel kind="mission" id={x.mission_id} /></a>.
          </>
        ) : (
          'This session is not for a mission.'
        )}
      </p>
      {x.mode === 'headless' /* the record of an execution, not a choice */ ? null : !can('control') ? (
        <p className="hint">This client does not hold the “control” scope.</p>
      ) : (
        <>
          {ms.error && !ms.data ? <p className="unavailable" role="alert">The missions could not be read.</p> : null}
          {choices.length || back ? (
            <>
              <label>
                Mission
                <select value={picked} onChange={(e) => setChosen(e.target.value)}>
                  <option value="">choose…</option>
                  {back ? <option value="none">Not for a mission</option> : null}
                  {choices.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.title}
                    </option>
                  ))}
                </select>
              </label>
              <ActionButton
                label={back ? 'Change' : 'Continue mission'}
                scope="control"
                disabled={picked ? null : 'Choose a mission.'}
                run={(key) => api.linkSession(send(), x.id, { mission_id: picked === 'none' ? null : picked, idempotency_key: key })}
                sig={tupleKey(x.id, picked)}
                onDone={() => setChosen('')}
                reread={[paths.listSessions(), paths.getSession(x.id)]}
              />
            </>
          ) : ms.data ? (
            <p className="hint">No unfinished mission of this session’s project to continue.</p>
          ) : null}
        </>
      )}
    </div>
  );
}

export function SessionInspector({ id, tab, onTab }: { id: string; tab?: string; onTab: (t: string) => void }) {
  const s = useRead<Session & { lineage?: string[]; targets?: string[] }>(paths.getSession(id));
  const current = tab && INSPECTOR_TABS.session.includes(tab) ? tab : 'brief';
  const changed = useChanged();
  // held here: the deleted record draws no buttons to hold it
  const [onlyEntry, setOnlyEntry] = useState('');
  return (
    <Loadable snap={s} what="the session">
      {(x) => (
        <div className="inspector-body">
          <header className="insp-head">
            <h1 tabIndex={-1}>{x.title || 'Session'}</h1>
            <div className="meta">
              <SessionState x={x} />
              <span>{x.mode}</span>
              <Fresh snap={s} />
            </div>
            <Resources r={x} />
            <LaunchFailure error={x.launch_error} />
            <Details
              rows={[
                ['Session id', x.id],
                ['Account id', x.account_id],
                ['Mission id', x.mission_id],
                ['Project id', x.project_id],
                ['Workspace id', x.workspace_id],
                ['Continues session (id)', x.handoff_from_session_id],
              ]}
            />
            {x.deleted_at ? (
              <p className="hint" role="status">This session was deleted. Archeus keeps this record of it for the missions that used it.{onlyEntry === x.id ? ` ${ONLY_ENTRY}` : ''}</p>
            ) : (
              <>
                <SessionMission key={`mission-${x.id}`} x={x} />
                <SessionActions x={x} later={(x.targets ?? []).at(-1)} />
                <StartMission key={`start-${x.id}`} x={x} />
                <SessionCuration key={x.id} x={x} onOnlyEntry={() => setOnlyEntry(x.id)} />
              </>
            )}
          </header>
          <Tabs label="Session" current={current} onSelect={onTab} tabs={INSPECTOR_TABS.session.map((t) => ({ id: t, label: TAB_LABEL[t] }))} />
          <div role="tabpanel" id={`panel-${current}`} aria-labelledby={`tab-${current}`} className="panel">
            {current === 'brief' && <Brief id={id} />}
            {current === 'transcript' && <Transcript key={x.id} x={x} />}
            {current === 'versions' && <SavedFiles key={x.id} x={x} />}
            {current === 'lineage' && (
              <ol className="list">
                {[...(x.lineage ?? []), x.id, ...(x.targets ?? [])].map((y) => (
                  <li key={y} {...thread(changed('session', y))}>
                    <Changed on={changed('session', y)} />
                    {y === x.id ? <strong>this session</strong> : <a href={objectHref('session', y)}>{(x.lineage ?? []).includes(y) ? 'an earlier session' : 'a later session'}</a>}
                  </li>
                ))}
              </ol>
            )}
            {current === 'relations' && <Relations of={{ kind: 'session', id: x.id }} />}
          </div>
        </div>
      )}
    </Loadable>
  );
}

/** What mattered, what changed, what is unresolved, what to see next — built
 * by Core from current state (P12), never a replay of the transcript. */
function Brief({ id }: { id: string }) {
  const b = useRead<SessionBrief>(paths.sessionBrief(id));
  return (
    <Loadable snap={b} what="the brief">
      {(x) => {
        const m = x.mission as { title?: string; objective?: string; state?: string; id?: string } | null | undefined;
        const ch = x.changes as { count?: number; groups?: { ref: { kind: string; id: string }; headline: string; count: number }[] } | undefined;
        const ctx = x.context as { stale?: boolean; package_id?: string; missing_information?: string[] } | undefined;
        return (
          <>
            <p className="hint">As of event {x.as_of_seq}. This is rebuilt from current state; the transcript is not replayed.</p>
            <Section title="What mattered">
              {m ? (
                <p>
                  <a href={objectHref('mission', String(m.id))}>{m.title}</a> — {m.objective} {m.state ? <StateBadge machine="mission" state={m.state} /> : null}
                </p>
              ) : (
                <Empty>This session continues no mission.</Empty>
              )}
            </Section>
            <Section title="What changed since this session last looked">
              {ch?.groups?.length ? (
                <ul className="list">
                  {ch.groups.map((g) => (
                    <li key={g.ref.id}>
                      <a href={objectHref(g.ref.kind, g.ref.id)}><RefLabel kind={g.ref.kind} id={g.ref.id} /></a> · {g.headline} · {g.count}
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty>Nothing changed.</Empty>
              )}
            </Section>
            <Section title="What is unresolved">
              {ctx?.missing_information?.length ? (
                <ul className="list">
                  {ctx.missing_information.map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              ) : (
                <Empty>No missing information recorded.</Empty>
              )}
              {ctx?.stale ? <p className="warn">The context this session had is stale: resuming rebuilds it.</p> : null}
            </Section>
            <Section title="What to see next">
              {m?.id ? <a href={objectHref('mission', m.id, 'why')}>Why the mission is where it is</a> : <Empty>Nothing waits here.</Empty>}
            </Section>
          </>
        );
      }}
    </Loadable>
  );
}

/** A session's actions, and its way on (rulebook §16): one that was handed
 * off says where it continued; one that cannot be resumed — lost, or an
 * execution's own (it continues by hand-off) — offers the hand-off first. */
function SessionActions({ x, later }: { x: Session; later?: string }) {
  const resumable = x.state !== 'LOST' && x.mode !== 'headless';
  // Core's `targets` are the ids of the sessions this one was handed off to
  const next = useRead<Session>(later ? paths.getSession(later) : null);
  const h = useRead<HarnessList>(paths.listHarnesses());
  const [harness, setHarness] = useState('');
  const [account, setAccount] = useState('');
  const [model, setModel] = useState('');
  const [reason, setReason] = useState('');
  // '' keeps what the session holds; a mode belongs to the tool it was picked for
  const [again, setAgain] = useState('');
  const [mode, setMode] = useState('');
  const tool = (id: string) => (h.data?.harnesses ?? []).find((y) => y.id === id);
  const own = tool(x.harness_id);
  // what Core's refusal offers: the asking modes, to send the same again in one of them (Q502)
  const [offer, setOffer] = useState<{ act: 'resume' | 'handoff'; modes: string[] } | null>(null);
  const offering = <T,>(act: 'resume' | 'handoff', sent: Promise<T>) => {
    setOffer(null);
    return sent.catch((e: unknown) => {
      setOffer({ act, modes: offeredModes(e) });
      throw e;
    });
  };
  // picking one sets the mode above; the command's own button sends it again
  const offered = (act: 'resume' | 'handoff', of: ReturnType<typeof tool>, value: string, set: (v: string) => void, then: string) =>
    offer?.act === act && offer.modes.length ? (
      <div className="row" role="group" aria-label="Modes that ask first">
        <span className="hint">Pick one, then press {then}:</span>
        {offer.modes.map((m) => (
          <button key={m} type="button" className="btn secondary" aria-pressed={value === m} onClick={() => set(m)}>
            {modeName(of, m)}
          </button>
        ))}
      </div>
    ) : null;
  const reread = [paths.listSessions()];
  const modeSelect = (label: string, value: string, set: (v: string) => void, of: ReturnType<typeof tool>, empty: string) =>
    of?.permission_modes?.length ? (
      <label>
        {label}
        <select value={value} onChange={(e) => set(e.target.value)}>
          <option value="">{empty}</option>
          {of.permission_modes.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}: {m.meaning}
            </option>
          ))}
        </select>
      </label>
    ) : null;
  return (
    <div className="session-actions">
      {later ? (
        <p className="continue" data-continue="">
          Continued on <a href={objectHref('session', later)}>{next.data ? `the ${next.data.harness_id} session` : 'a later session'}</a>.
        </p>
      ) : null}
      {modeName(own, x.permission_mode) ? <p className="hint">Permissions: {modeName(own, x.permission_mode)}</p> : null}
      {resumable ? modeSelect('Permissions for the resume', again, setAgain, own, 'as before') : null}
      {resumable ? (
        <ActionButton label="Resume" scope="control" kind="primary" run={(key) => offering('resume', api.resumeSession(send(), x.id, { request_id: key, deliver_brief: true, permission_mode: again || null, idempotency_key: key }))} sig={tupleKey(x.id, again)} reread={reread} />
      ) : null}
      {resumable ? offered('resume', own, again, setAgain, 'Resume') : null}
      {x.state === 'OPEN' ? <ActionButton label="Close" scope="control" run={(key) => api.closeSession(send(), x.id, { idempotency_key: key })} reread={reread} /> : null}
      {!resumable && !later ? (
        <p className="hint" data-dead-end="">
          {x.state === 'LOST' ? 'Its provider session is gone, so it cannot be resumed.' : 'This session belongs to an execution: it continues by hand-off, not by resume.'}
        </p>
      ) : null}
      <details className="form" open={!resumable && !later}>
        <summary>{!resumable && !later ? 'Continue on another harness…' : 'Hand off to another harness…'}</summary>
        <p className="hint">A new session starts on the harness you choose, with what Core renders of the current state. This session is not changed.</p>
        <label>
          Target harness (required)
          <select
            value={harness}
            onChange={(e) => {
              setHarness(e.target.value);
              setMode('');
              setOffer(null);
            }}
          >
            <option value="">choose…</option>
            {(h.data?.harnesses ?? []).map((y) => (
              <option key={y.id} value={y.id}>
                {y.id}
              </option>
            ))}
          </select>
        </label>
        <label>
          Account (optional)
          <input value={account} onChange={(e) => setAccount(e.target.value)} className="mono" />
        </label>
        <label>
          Model (optional, in that harness’s own names)
          <input value={model} onChange={(e) => setModel(e.target.value)} className="mono" />
        </label>
        <label>
          Reason
          <input value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
        {modeSelect('Permissions', mode, setMode, tool(harness), harness === x.harness_id ? 'as this session' : 'the account’s own')}
        <ActionButton
          label="Hand off"
          // outside every project only admin opens a session, and a hand-off opens one
          scope={x.project_id ? 'control' : 'admin'}
          disabled={harness ? null : 'Choose the target harness.'}
          run={(key) => offering('handoff', api.handoffSession(send(), x.id, { request_id: key, harness_id: harness, account_id: account || null, model: model || null, reason: reason || null, permission_mode: mode || null, idempotency_key: key }))}
          sig={tupleKey(x.id, harness, account, model, reason, mode)}
          reread={reread}
        />
        {offered('handoff', tool(harness), mode, setMode, 'Hand off')}
      </details>
    </div>
  );
}

// ── clients (P15, §6.12): registrations, presence, pairing, revocation ──

function Devices() {
  const d = useRead<DeviceList>(paths.listDevices());
  const me = useRead<Sync>(paths.sync());
  const { local } = useMe();
  return (
    <>
      <Section title="Clients" actions={<Fresh snap={d} />}>
        <p className="hint">A client is one registered installation of an Archeus app. “Connected” means an event stream is open — not that someone is using it. The platform is what the client declared.</p>
        <Loadable snap={d} what="the clients">
          {(l) => {
            const groups = new Map<string, typeof l.devices>();
            for (const x of l.devices) {
              const k = x.host_label ?? 'unlabelled';
              groups.set(k, [...(groups.get(k) ?? []), x]);
            }
            return (
              <>
                {[...groups.entries()].map(([label, ds]) => (
                  <div key={label} className="device-group">
                    <h3>{label}</h3>
                    <ul className="list">
                      {ds.map((x) => (
                        <li key={x.id} data-device={x.id} data-presence={x.presence.state}>
                          <strong>{x.name}</strong> {x.id === me.data?.client.id ? <span className="tag">this client</span> : null} · {x.client_type} · platform {x.platform} (declared) · {x.origin === 'paired' ? 'paired' : 'on this computer'}
                          {x.origin === 'paired' && x.scopes.includes('admin') ? <> · <span className="tag attention">has admin rights</span></> : null}
                          <br />
                          <StateBadge machine="device" state={x.state} /> · {presenceLabel(x.presence)}
                          {x.presence.last_seen_at ? ` · last seen ${ago(x.presence.last_seen_at)}` : ''} · scopes {x.scopes.join(', ')} · step-up {x.capabilities.step_up}
                          {x.expires_at ? ` · expires ${x.expires_at.slice(0, 10)}` : ''}
                          {x.state === 'ACTIVE' ? (
                            <ActionButton
                              label="Revoke"
                              scope="admin"
                              kind="danger"
                              confirm="This client loses access at once and its open streams close. It cannot be undone: the client must be paired again."
                              run={(key) => api.revokeDevice(send(), x.id, { idempotency_key: key })}
                              reread={[paths.listDevices()]}
                              onDone={() => {
                                if (x.id === me.data?.client.id) {
                                  void clearToken();
                                  store.signal('self_revoked');
                                }
                              }}
                            />
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </>
            );
          }}
        </Loadable>
      </Section>
      {local ? <PairStart /> : <p className="hint">Pairing a new client starts on the computer running Archeus.</p>}
    </>
  );
}

// the words of archeus/cli/tui/present.py ADMIN_WARNING
const ADMIN_WARNING = 'With admin rights this device can add folders, on this computer or on the network, to a project (not a tool’s account folder or Archeus’s own data, nor one that contains them), change the rules for what agents may do and how much they do on their own, create and switch on automations that start agents, change what new sessions use and accounts may spend, and revoke your other paired devices. It can merge a worktree into your branch. It has to choose a PIN when it pairs, and these ask for that PIN: adding a network folder or mapped drive, a change to the rules, letting agents do more on their own, creating or switching on an automation, raising or lifting a spending limit (also a project’s), and a session mode that does not ask. A rule made with it can let agents act without asking for your PIN. Whoever holds the device unlocked has these rights until you revoke it, and what was changed before that stays. What is only for this computer stays refused to it.';
const WITH_ADMIN: ('observe' | 'control' | 'approve' | 'admin')[] = ['observe', 'control', 'approve', 'admin'];

function PairStart() {
  const [admin, setAdmin] = useState(false);
  const [name, setName] = useState('');
  const [label, setLabel] = useState('');
  const [code, setCode] = useState<PairingCode | null>(null);
  const [left, setLeft] = useState(0);
  // Hide pressed and the withdraw failed: the code stays shown and still works (owner Q297)
  const [stuck, setStuck] = useState(false);
  // replaced codes whose withdraw failed and that have not expired yet (owner Q342)
  const [old, setOld] = useState(0);
  useEffect(() => {
    setStuck(false);
    if (!code) return;
    const until = performance.now() + code.expires_in * 1000;
    const t = setInterval(() => {
      const s = Math.max(0, Math.ceil((until - performance.now()) / 1000));
      setLeft(s);
      if (!s) setCode(null);
    }, 1000);
    setLeft(code.expires_in);
    return () => clearInterval(t);
  }, [code]);
  const withdraw = (shown: PairingCode): Promise<boolean> => {
    try {
      return api.pairWithdraw(send(), { code: shown.code }).then(() => true, () => false);
    } catch {
      // no session to send with (Q303): the code still expires on its own
      return Promise.resolve(false);
    }
  };
  // leaving the Clients page unmounts this form: a code still shown must not stay redeemable
  const shown = useRef(code);
  shown.current = code;
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (shown.current) withdraw(shown.current);
    };
  }, []);
  const hide = () => {
    if (!code) return;
    const was = code;
    void withdraw(was).then((ok) => {
      if (!mounted.current) return;
      if (ok) setCode((c) => (c === was ? null : c));
      else setStuck(true);
    });
  };
  return (
    <Section title="Pair a client">
      <form className="form" onSubmit={(e) => e.preventDefault()}>
        <label>
          Name (what the new client is called here)
          <input value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label>
          Host label (your name for the machine or phone it runs on)
          <input value={label} onChange={(e) => setLabel(e.target.value)} />
        </label>
        <label className="check">
          <input type="checkbox" checked={admin} aria-describedby={admin ? 'pair-admin-warning' : undefined} onChange={(e) => setAdmin(e.target.checked)} /> Give this device admin rights
        </label>
        {admin ? <p className="warn" id="pair-admin-warning" role="status">{ADMIN_WARNING}</p> : null}
        <ActionButton
          label="Start pairing"
          scope="admin"
          run={() => api.pairStart(send(), { name: name || null, host_label: label || null, scopes: admin ? WITH_ADMIN : null })}
          onDone={(out) => {
            // the request outlived the form: nothing shows this code, so withdraw it now
            if (!mounted.current) {
              withdraw(out as PairingCode);
              return;
            }
            setAdmin(false);
            const was = code;
            setCode(out as PairingCode);
            if (!was) return;
            void withdraw(was).then((ok) => {
              if (ok || !mounted.current) return;
              setOld((n) => n + 1);
              // its remaining life is at most expires_in, so the note never ends early
              setTimeout(() => setOld((n) => n - 1), was.expires_in * 1000);
            });
          }}
        />
      </form>
      {old ? (
        <p className="warn" role="alert">Could not withdraw the previous code; it stays valid until it expires.</p>
      ) : null}
      {code ? (
        <div className="pairing" role="status">
          <p>
            Valid for <strong>{left} s</strong>, once. Scopes: {code.scopes.join(', ')}.{' '}
            <button type="button" onClick={hide}>Hide code</button>
          </p>
          {code.scopes.includes('admin') ? <p className="warn">This code gives admin rights to the device that uses it.</p> : null}
          {stuck ? (
            <p className="warn">Could not withdraw this code; it stays valid for {left} s.</p>
          ) : null}
          {code.url ? (
            <>
              <QR text={code.url} label="QR code of the pairing link" />
              <p className="mono break">{code.url}</p>
            </>
          ) : (
            <p className="hint">
              No remote host is configured, so a phone cannot reach this computer yet: start Core with <span className="mono">archeus core --remote-host &lt;name&gt;</span> behind an HTTPS tunnel. On this computer, open <span className="mono">{`${location.origin}/#pair=${code.code}`}</span>.
            </p>
          )}
        </div>
      ) : null}
    </Section>
  );
}

// ── appearance: theme, contrast and motion, this client's own (ADR-0044) ──

export const MOTION_KEY = 'archeus-motion';

export function readMotionPref(): MotionPref {
  try {
    return localStorage.getItem(MOTION_KEY) === 'reduced' ? 'reduced' : 'system';
  } catch {
    return 'system';
  }
}

export function applyMotion() {
  const sys = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  document.documentElement.dataset.motion = motionMode(sys, readMotionPref());
}

type Theme = 'system' | 'dark' | 'light';
type Contrast = 'system' | 'standard' | 'high';
type AppearancePref = { theme: Theme; contrast: Contrast };

declare global {
  /** The appearance boot's own function (src/state/appearance.js): stores a choice, applies what is stored. */
  function archeusAppearance(next?: AppearancePref): AppearancePref;
}

function Appearance() {
  const [look, setLook] = useState<AppearancePref>(() => archeusAppearance());
  const [pref, setPref] = useState<MotionPref>(readMotionPref());
  const choose = (next: AppearancePref) => setLook(archeusAppearance(next));
  return (
    <>
      <p className="hint">Kept by this client only: another browser, the desktop app or a phone chooses its own. Windows contrast themes always win.</p>
      <Section title="Theme">
        <label>
          <select aria-label="Theme" value={look.theme} onChange={(e) => choose({ ...look, theme: e.target.value as Theme })}>
            <option value="system">Follow the system</option>
            <option value="dark">Dark</option>
            <option value="light">Light</option>
          </select>
        </label>
      </Section>
      <Section title="Contrast">
        <label>
          <select aria-label="Contrast" value={look.contrast} onChange={(e) => choose({ ...look, contrast: e.target.value as Contrast })}>
            <option value="system">Follow the system</option>
            <option value="standard">Standard</option>
            <option value="high">High</option>
          </select>
        </label>
      </Section>
      <Section title="Motion">
        <label>
          <select
            aria-label="Motion"
            value={pref}
            onChange={(e) => {
              const v = e.target.value as MotionPref;
              setPref(v);
              try {
                localStorage.setItem(MOTION_KEY, v);
              } catch {
                /* a display preference: without storage it follows the system */
              }
              applyMotion();
            }}
          >
            <option value="system">Follow the system</option>
            <option value="reduced">Reduced: no movement, changes appear at once</option>
          </select>
        </label>
      </Section>
      <Notifications />
    </>
  );
}

const NOTIFY_SAYS: Record<NotifyState, string> = {
  unsupported: 'This browser has no notifications.',
  blocked: 'The browser blocks notifications for this page: allow them in its site settings.',
  on: 'Shown only while this tab is hidden, once per item. Nothing leaves this browser.',
  off: 'Off. Turning it on asks the browser for permission.',
};

function Notifications() {
  const [wanted, setWanted] = useState(() => notifyWanted(browserStorage()));
  const [permission, setPermission] = useState(typeof Notification === 'undefined' ? undefined : Notification.permission);
  const state = notifyState(wanted, permission);
  const choose = (on: boolean) => {
    if (!on) {
      setNotifyWanted(browserStorage(), false);
      return setWanted(false);
    }
    void Notification.requestPermission().then((p) => {
      setPermission(p);
      setNotifyWanted(browserStorage(), p === 'granted');
      setWanted(p === 'granted');
    }).catch(() => {
      setPermission('denied');
      setWanted(false);
    });
  };
  return (
    <Section title="Notifications">
      <label>
        <input type="checkbox" checked={state === 'on'} disabled={state === 'unsupported' || state === 'blocked'} onChange={(e) => choose(e.target.checked)} /> Tell me when something needs me and this tab is hidden
      </label>
      <p className="hint">{NOTIFY_SAYS[state]}</p>
    </Section>
  );
}

// ── about: this Core, this client ──

function About() {
  const h = useRead<Health>(paths.health());
  const s = useRead<Sync>(paths.sync());
  return (
    <>
      <Section title="This Core">
        <Loadable snap={h} what="Core's health">
          {(x) => (
            <KV
              rows={[
                ['Version', x.core.version],
                ['Schema', String(x.core.schema)],
                ['Started', ago(x.core.started_at)],
                ['Engine', `${x.engine.state} (${x.engine.parked} parked)`],
                ['Workers', `world ${x.world.state} · knowledge ${x.knowledge.state} · intent ${x.intent.state} · plan ${x.plan.state} · policy ${x.policy.state} · metrics ${x.metrics.state}`],
              ]}
            />
          )}
        </Loadable>
      </Section>
      <Versions />
      <DiskCleanup />
      <HealthSection />
      <Section title="This client">
        <Loadable snap={s} what="this client">
          {(x) => (
            <>
            <Details rows={[['Core instance', x.core.instance], ['This client (device id)', x.client.id], ['Principal id', x.client.principal_id as string | undefined]]} />
            <KV
              rows={[
                ['Registered as', `${x.client.name} (${x.client.origin})`],
                ['Scopes', x.client.scopes.join(', ')],
                ['Events kept', `${x.floor_seq} – ${x.head_seq}`],
              ]}
            />
            </>
          )}
        </Loadable>
      </Section>
      <Estop health={h} />
    </>
  );
}

/** P22-42: what is installed, what is out, and the command to copy. Core
 * words the status; nothing is checked until the button is pressed. */
function Versions() {
  const u = useRead<UpdateList>(paths.listUpdates());
  return (
    <Section title="Installed tools and updates" actions={<Fresh snap={u} />}>
      <Loadable snap={u} what="the versions">
        {(l) => (
          <>
            <table className="grid versions">
              <thead>
                <tr>
                  <th scope="col">Tool</th>
                  <th scope="col">Installed</th>
                  <th scope="col">Newest known</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {l.tools.map((t) => (
                  <tr key={t.id} data-tool={t.id}>
                    <th scope="row">{t.name}</th>
                    <td>{t.installed ?? '—'}</td>
                    <td>
                      {t.newest ?? '—'}
                      {t.checked_at ? <div className="muted">checked {ago(t.checked_at)}</div> : null}
                    </td>
                    <td>
                      {t.status}
                      {t.command ? <div className="mono break">{t.command}</div> : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {l.checking ? <p role="status">A check is still running: the release list has not answered yet.</p> : null}
          </>
        )}
      </Loadable>
      <ActionButton label="Check for updates" scope="control" run={() => api.checkUpdates(send(), {})} reread={[paths.listUpdates()]} />
    </Section>
  );
}

// ── health (P21 D2, D12): accounts and resources that need you, and the finished days ──

function HealthSection() {
  const att = useRead<Attention>(paths.attentionItems());
  const m = useRead<MetricsDaily>(paths.metricsDays({ days: 7 }));
  return (
    <Section title="Health">
      <Loadable snap={att} what="what needs you">
        {(a) => {
          const mine = a.items.filter((i) => i.kind === 'account' || (i.kind === 'mission' && i.reason_code === 'no_resource'));
          return mine.length ? (
            <ul className="rows" data-health-attention="">
              {mine.map((i) => (
                <li key={i.kind + i.ref.id} className="row-item">
                  <StateBadge machine={own(MACHINE, i.kind) ?? ''} state={i.state} /> <a href={Object.hasOwn(LINK, i.kind) ? LINK[i.kind](i) : '#/attention'}>{attentionLabel(i)}</a>
                  {i.reason ? ` · ${i.reason}` : null}
                </li>
              ))}
            </ul>
          ) : (
            <Empty>No account needs you, and no mission waits for a resource.</Empty>
          );
        }}
      </Loadable>
      <Loadable snap={m} what="the daily figures">
        {(x) => {
          if (!x.days.length) return <Empty>No finished day yet: a day's figures appear once it has ended (UTC).</Empty>;
          const last = x.days[0].metrics;
          const bands = Object.entries(last.cost_per_mission_band as Record<string, { missions: number; cost_usd_mean: number | null }>);
          const tokens = Object.entries(last.context_tokens_per_task_kind as Record<string, number>);
          return (
            <>
              <table className="grid" data-metrics-daily="">
                <thead>
                  <tr>
                    <th scope="col">Day (UTC)</th>
                    <th scope="col">Completed</th>
                    <th scope="col">Failed</th>
                    <th scope="col">Median time to complete</th>
                    <th scope="col">Approvals per mission</th>
                    <th scope="col">Fallback rate</th>
                    <th scope="col">Verification failures</th>
                  </tr>
                </thead>
                <tbody>
                  {x.days.map(({ day, metrics: d }) => (
                    <tr key={day}>
                      <th scope="row">{day}</th>
                      <td>{d.missions_completed}</td>
                      <td>{d.missions_failed}</td>
                      <td>{known(d.median_time_to_complete_s, spanText)}</td>
                      <td>{known(d.approvals_per_mission, String)}</td>
                      <td>{known(d.fallback_rate, pct)}</td>
                      <td>{known(d.verification_failure_rate, pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <KV
                rows={[
                  [`Cost per mission, ${x.days[0].day}`, bands.length ? bands.map(([b, v]) => `${b}: ${v.missions} mission${v.missions === 1 ? '' : 's'}, ${known(v.cost_usd_mean, (n) => `$${n.toFixed(2)} mean`)}`).join(' · ') : 'no mission ended'],
                  [`Context tokens by task kind, ${x.days[0].day}`, tokens.length ? tokens.map(([k, n]) => `${k} ${n.toLocaleString()}`).join(' · ') : 'none recorded'],
                ]}
              />
            </>
          );
        }}
      </Loadable>
    </Section>
  );
}

/** The emergency stop (P20 F7, F8): the state Core reports, in words, and only
 * the action that applies to it. Nothing is guessed while Core cannot be
 * reached, and the one status line is what Core answered, shown while the
 * state it describes holds. */
function Estop({ health }: { health: Snapshot<Health> }) {
  const conn = useConn();
  const [said, setSaid] = useState<ReturnType<typeof estopSaid> | null>(null);
  const [pin, setPin] = useState('');
  // D10 (V2-3, 2026-10-15): a paired client re-arms with its PIN; a local one by being local
  const stepUp = useRead<Sync>(paths.sync()).data?.client.capabilities.step_up;
  const armed = canCommand(conn.conn) ? health.data?.armed : undefined;
  const shown = said && (said.when === undefined || said.when === armed) ? said : null;
  return (
    <Section title="Emergency stop">
      <p data-armed={armed === undefined ? 'unknown' : String(armed)}>
        {armed === false ? <span className="tag blocked">{armedText(armed)}</span> : armedText(armed)}
      </p>
      {armed === true ? (
        <div className="row">
          <ActionButton label="Emergency stop" scope="control" kind="danger" confirm="Every running execution is killed now and Archeus refuses new work until you re-arm it. Missions are not lost; they wait." run={(key) => api.estop(send(), { idempotency_key: key })} reread={['/v1']} report={(o) => setSaid(estopSaid('estop', o))} />
        </div>
      ) : armed === false ? (
        <>
          {stepUp === 'pin' ? (
            <label className="pin">
              This client’s PIN (re-arming from a paired client needs it)
              <input type="password" inputMode="numeric" autoComplete="off" pattern="[0-9]*" value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))} maxLength={12} />
            </label>
          ) : null}
          <div className="row">
            <ActionButton label="Re-arm" scope="control" disabled={stepUp === 'none' ? 'This client has no PIN, so it cannot re-arm: re-arm on the desktop.' : stepUpBlocked(stepUp, pin)} run={(key) => api.rearm(send(), { idempotency_key: key, step_up: stepUp === 'pin' ? pin : undefined })} sig={stepUp === 'pin' ? pin : undefined} reread={['/v1']} report={(o) => { setPin(''); setSaid(estopSaid('rearm', o)); }} />
          </div>
        </>
      ) : null}
      <p className="hint" role="status" data-estop-said>
        {shown && !shown.alert ? shown.text : null}
      </p>
      {shown?.alert ? (
        <p className="err" role="alert" data-estop-said>
          {shown.text}
        </p>
      ) : null}
    </Section>
  );
}
