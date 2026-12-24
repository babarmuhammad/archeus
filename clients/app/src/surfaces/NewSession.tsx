// Start a new session of a coding tool in a terminal window on the computer
// that runs Archeus. Core opens the window and records how it went.
import { useState } from 'react';
import { api, paths, type Account, type AccountList, type Harness, type HarnessList, type Project, type ProjectList, type Session, type SessionOutcome } from '../api/generated.ts';
import { useRead } from '../data/cache.ts';
import { tupleKey } from '../data/commands.ts';
import { send } from '../data/core.ts';
import { accountsFor, chosen as choose, effortsFor, launchBody, launchProblem, modeProblem, pickableModes, startable, whyNot, type Choice, type Defaults } from '../state/newsession.ts';
import { ActionButton, StateBadge, useMe } from '../components/ui.tsx';
import { objectHref } from '../nav/destinations.ts';
import { sessionTitle } from './SessionRecord.tsx';

/** A session whose window never opened is not shown as open. */
export const SessionState = ({ x }: { x: Session }) =>
  x.state === 'OPEN' && x.launch_error ? <span className="warn">Launch failed</span> : <StateBadge machine="session" state={x.state} />;

export const LaunchFailure = ({ error }: { error: unknown }) => {
  const text = launchProblem(error);
  return text ? (
    <p className="warn" role="alert">
      {text}
    </p>
  ) : null;
};

export function NewSession({ project }: { project?: Project }) {
  const { can } = useMe();
  return can('control') ? <Form fixed={project} /> : null;
}

const select = (label: string, value: string, change: (v: string) => void, options: [string, string][], empty?: string) => (
  <label>
    {label}
    <select value={value} onChange={(e) => change(e.target.value)}>
      {empty !== undefined ? <option value="">{empty}</option> : null}
      {options.map(([v, text]) => (
        <option key={v} value={v}>
          {text}
        </option>
      ))}
    </select>
  </label>
);

/** Tool, account, model, effort and permission mode, for a new session and for a project's
 * default. `set` gets what was picked; picking a tool forgets the rest. */
export function ToolFields({ choice, set, tools, accounts, noTool }: { choice: Choice; set: (patch: Partial<Choice>) => void; tools: Harness[]; accounts: Account[]; noTool?: string }) {
  const tool = tools.find((h) => h.id === choice.harness);
  const modes = pickableModes(tool);
  const picked = modes.find((m) => m.id === choice.mode);
  return (
    <>
      {select('Tool', choice.harness, (v) => set({ harness: v }), tools.map((h) => [h.id, h.id]), noTool)}
      {select('Account', choice.account, (v) => set({ account: v }), accountsFor(accounts, choice.harness).map((a) => [a.id, String(a.label)]), 'the tool’s own')}
      {tool?.presets?.length ? (
        <div className="row" role="group" aria-label="Presets">
          <span className="hint">Presets</span>
          {tool.presets.map((p) => (
            <button key={p.name} type="button" className="btn secondary" title={`${p.meaning}: ${p.model}, ${p.effort}`} onClick={() => set({ model: p.model, effort: p.effort })}>
              {p.name}
            </button>
          ))}
        </div>
      ) : null}
      {select('Model', choice.model, (v) => set({ model: v, effort: '' }), (tool?.models ?? []).map((m) => [String(m.id), String(m.id)]), 'the tool’s default')}
      {select('Effort', choice.effort, (v) => set({ effort: v }), effortsFor(tool, choice.model).map((e) => [e, e]), 'the tool’s default')}
      {modes.length ? select('Permissions', choice.mode, (v) => set({ mode: v }), modes.map((m) => [m.id, m.name]), 'the account’s own') : null}
      {picked ? <p className="hint">{picked.meaning}</p> : null}
      {modeProblem(tool, choice.mode, choice.model) ? (
        <p className="warn" role="status">
          {modeProblem(tool, choice.mode, choice.model)}
        </p>
      ) : null}
    </>
  );
}

const Notes = ({ list }: { list?: string[] }) => (
  <>
    {(list ?? []).map((why) => (
      <p key={why} className="warn">
        {why}
      </p>
    ))}
  </>
);

function Form({ fixed }: { fixed?: Project }) {
  const ps = useRead<ProjectList>(fixed ? null : paths.listProjects());
  const hs = useRead<HarnessList>(paths.listHarnesses());
  const as = useRead<AccountList>(paths.listAccounts());
  const [chosen, setChosen] = useState('');
  const [touched, setTouched] = useState<Partial<Choice>>({});
  const [sent, setSent] = useState<SessionOutcome | null>(null);
  const projects = (ps.data?.projects ?? []).filter((p) => p.state !== 'ARCHIVED' && !p.hidden_at);
  const project = fixed ?? projects.find((p) => p.id === chosen) ?? (projects.length === 1 ? projects[0] : undefined);
  const detail = useRead<Project>(project ? paths.getProject(project.id) : null);
  const tools = startable(hs.data?.harnesses ?? []);
  const picked = choose(touched, (detail.data?.session_defaults_now ?? {}) as Defaults, tools[0]?.id ?? '');
  const tool = tools.find((h) => h.id === picked.harness) ?? tools[0];
  const choice = { ...picked, harness: tool?.id ?? '' };
  const set = (patch: Partial<Choice>) => setTouched(patch.harness === undefined ? { ...touched, ...patch } : { harness: patch.harness, folder: touched.folder });
  // a press before the defaults are read would start without them
  const reading = project && !detail.data && !detail.error ? 'Reading the project’s defaults…' : null;
  return (
    <details className="form" data-new-session="">
      <summary>New session</summary>
      <p className="hint">
        Opens a terminal window on the computer that runs Archeus, in the project’s folder. It does not open on a phone or another device you are reading this on.
      </p>
      {fixed ? null : select('Project', project?.id ?? '', (v) => {
        setChosen(v);
        setTouched({});
      }, projects.map((p) => [p.id, p.name]), 'choose…')}
      {project && project.root_paths.length > 1
        ? select('Folder', choice.folder || project.root_paths[0]!, (v) => set({ folder: v }), project.root_paths.map((p) => [p, p]))
        : null}
      <Notes list={detail.data?.session_notes} />
      <ToolFields choice={choice} set={set} tools={tools} accounts={as.data?.accounts ?? []} />
      <ActionButton
        label="Start session"
        scope="control"
        kind="primary"
        disabled={whyNot(project, tool) ?? modeProblem(tool, choice.mode, choice.model) ?? reading}
        run={(key) => api.createSession(send(), launchBody(project!, choice, key))}
        sig={tupleKey(project?.id ?? '', choice.folder, choice.harness, choice.account, choice.model, choice.effort, choice.mode)}
        onDone={(out) => setSent(out as SessionOutcome)}
        reread={[paths.listSessions()]}
      />
      {sent ? <Started key={sent.id} out={sent} /> : null}
    </details>
  );
}

function Started({ out }: { out: SessionOutcome }) {
  const s = useRead<Session>(paths.getSession(out.id));
  const x = s.data;
  const error = x ? x.launch_error : out.launch?.error;
  return (
    <>
      <ul className="rows">
        <li className="row-item" data-session={out.id}>
          <a className="row-link" href={objectHref('session', out.id)}>
            {x ? <SessionState x={x} /> : null}
            <span className="title">{x ? sessionTitle(x) : 'The new session'}</span>
          </a>
        </li>
      </ul>
      {error ? (
        <>
          <LaunchFailure error={error} />
          <ActionButton label="Resume" scope="control" run={(key) => api.resumeSession(send(), out.id, { request_id: key, deliver_brief: true, idempotency_key: key })} reread={[paths.listSessions()]} />
        </>
      ) : (
        <p className="hint" role="status">
          {out.launch?.launched ? 'Started on the computer that runs Archeus.' : 'This request had already been sent: no second window was opened.'}
        </p>
      )}
    </>
  );
}
