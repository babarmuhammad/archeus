// Start a new session of a coding tool in a terminal window on the computer
// that runs Archeus. Core opens the window and records how it went.
import { useState } from 'react';
import { api, paths, type AccountList, type HarnessList, type Project, type ProjectList, type Session, type SessionOutcome } from '../api/generated.ts';
import { useRead } from '../data/cache.ts';
import { tupleKey } from '../data/commands.ts';
import { send } from '../data/core.ts';
import { accountsFor, effortsFor, launchBody, launchProblem, startable, whyNot, type Choice } from '../state/newsession.ts';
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

const NONE: Choice = { harness: '', account: '', model: '', effort: '', folder: '' };

function Form({ fixed }: { fixed?: Project }) {
  const ps = useRead<ProjectList>(fixed ? null : paths.listProjects());
  const hs = useRead<HarnessList>(paths.listHarnesses());
  const as = useRead<AccountList>(paths.listAccounts());
  const [chosen, setChosen] = useState('');
  const [pick, setPick] = useState(NONE);
  const [sent, setSent] = useState<SessionOutcome | null>(null);
  const projects = (ps.data?.projects ?? []).filter((p) => p.state !== 'ARCHIVED' && !p.hidden_at);
  const project = fixed ?? projects.find((p) => p.id === chosen) ?? (projects.length === 1 ? projects[0] : undefined);
  const tools = startable(hs.data?.harnesses ?? []);
  const tool = tools.find((h) => h.id === pick.harness) ?? tools[0];
  const choice = { ...pick, harness: tool?.id ?? '' };
  const set = (patch: Partial<Choice>) => setPick({ ...pick, ...patch });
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
  return (
    <details className="form" data-new-session="">
      <summary>New session</summary>
      <p className="hint">
        Opens a terminal window on the computer that runs Archeus, in the project’s folder. It does not open on a phone or another device you are reading this on.
      </p>
      {fixed ? null : select('Project', project?.id ?? '', (v) => {
        setChosen(v);
        set({ folder: '' });
      }, projects.map((p) => [p.id, p.name]), 'choose…')}
      {project && project.root_paths.length > 1
        ? select('Folder', choice.folder || project.root_paths[0]!, (v) => set({ folder: v }), project.root_paths.map((p) => [p, p]))
        : null}
      {select('Tool', choice.harness, (v) => set({ harness: v, account: '', model: '', effort: '' }), tools.map((h) => [h.id, h.id]))}
      {select('Account', choice.account, (v) => set({ account: v }), accountsFor(as.data?.accounts ?? [], choice.harness).map((a) => [a.id, String(a.label)]), 'the tool’s own')}
      {select('Model', choice.model, (v) => set({ model: v, effort: '' }), (tool?.models ?? []).map((m) => [String(m.id), String(m.id)]), 'the tool’s default')}
      {select('Effort', choice.effort, (v) => set({ effort: v }), effortsFor(tool, choice.model).map((e) => [e, e]), 'the tool’s default')}
      <ActionButton
        label="Start session"
        scope="control"
        kind="primary"
        disabled={whyNot(project, tool)}
        run={(key) => api.createSession(send(), launchBody(project!, choice, key))}
        sig={tupleKey(project?.id ?? '', choice.folder, choice.harness, choice.account, choice.model, choice.effort)}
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
