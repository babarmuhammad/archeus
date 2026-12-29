// World (p16-design-gate §6.8, §6.5): projects with their repositories and
// architecture state, and what Archeus knows — with provenance, supersession
// and relations. List-first; the spatial view is P18's.
import { useEffect, useRef, useState } from 'react';
import { paths, api, type Forgotten, type InspectionList, type KnowledgeDetail, type KnowledgeList, type Project, type ProjectList } from '../api/generated.ts';
import { CoreError } from '../api/transport.ts';
import { explain, newKey, tupleKey } from '../data/commands.ts';
import { canCommand } from '../data/connection.ts';
import { useConn } from '../data/cache.ts';
import { send } from '../data/core.ts';
import { useRead } from '../data/cache.ts';
import { INSPECTOR_TABS, TAB_LABEL, href, objectHref } from '../nav/destinations.ts';
import { ago } from '../state/present.ts';
import { coreQuery, filterFromQuery, filterItems, knowledgeHref, knownNumbers, KNOWLEDGE_STATES, KNOWLEDGE_TYPES, NO_PROJECT, NO_PROJECT_WORDS, PAST_WORDS, type KnowledgeFilter, type Num } from '../state/knowledge.ts';
import { GraphLink, Relations } from '../components/Relations.tsx';
import { useWide } from '../graph/wide.ts';
import { ActionButton, Changed, Details, Empty, Fresh, KV, Loadable, Prose, RefLabel, Section, StateBadge, Tabs, thread, useChanged, useMe } from '../components/ui.tsx';
import { FolderField } from '../components/FolderField.tsx';
import { ProjectInstructions } from './Instructions.tsx';
import { NewSession } from './NewSession.tsx';
import { Review } from './Review.tsx';
import { ProjectDefaults, ProjectPrivacy } from './ProjectDefaults.tsx';
import { Worktrees } from './Worktrees.tsx';

export function WorldView({ review, knowledge }: { review?: { project?: string }; knowledge?: { query?: string } }) {
  const p = useRead<ProjectList>(paths.listProjects());
  const [kind, setKind] = useState<'projects' | 'knowledge'>(review || knowledge ? 'knowledge' : 'projects');
  const shown = review || knowledge ? 'knowledge' : kind;
  function select(k: string) {
    setKind(k as typeof kind);
    if (review || knowledge) location.hash = '#/world';
  }
  // a number on a project's page opens this view from the same destination, so
  // nothing else moves the focus off the link that went away
  const title = useRef<HTMLHeadingElement>(null);
  const fromNumber = useRef(!!knowledge?.query);
  useEffect(() => {
    if (fromNumber.current) title.current?.focus();
  }, []);
  const changed = useChanged();
  const [showHidden, setShowHidden] = useState(false);
  return (
    <div className="view">
      <h1 tabIndex={-1} ref={title}>World</h1>
      <WorldGraphLink />
      <Tabs label="World" current={shown} onSelect={select} tabs={[{ id: 'projects', label: 'Projects' }, { id: 'knowledge', label: 'Knowledge' }]} />
      <div role="tabpanel" id={`panel-${shown}`} aria-labelledby={`tab-${shown}`}>
        {shown === 'projects' ? (
          <>
            <Fresh snap={p} />
            <Loadable snap={p} what="the projects">
              {(l) => {
                const hidden = l.projects.filter((x) => x.hidden_at).length;
                const shown = l.projects.filter((x) => showHidden || !x.hidden_at);
                return (
                  <>
                    {shown.length ? (
                      <ul className="rows">
                        {shown.map((x) => (
                          <li key={x.id} className="row-item" data-project={x.id} {...thread(changed('project', x.id))}>
                            <a className="row-link" href={href({ view: 'world', project: x.id })}>
                              <span className="title">{x.name}</span>
                              <Changed on={changed('project', x.id)} />
                              {x.hidden_at ? <span className="status">Hidden</span> : null}
                              <span className="status">
                                {(x.repositories ?? []).length} {(x.repositories ?? []).length === 1 ? 'repository' : 'repositories'}
                              </span>
                              {(x.repositories ?? []).map((r) => (
                                <StateBadge key={r.id} machine="architecture" state={r.architecture_state} />
                              ))}
                            </a>
                            {x.hidden_at ? <HideProject project={x} /> : null}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <Empty>{hidden ? 'Every project is hidden.' : 'No project yet. Create one below.'}</Empty>
                    )}
                    {hidden ? (
                      <label className="check">
                        <input type="checkbox" checked={showHidden} onChange={(e) => setShowHidden(e.target.checked)} /> Show hidden projects ({hidden})
                      </label>
                    ) : null}
                  </>
                );
              }}
            </Loadable>
            <NewProject />
          </>
        ) : review ? (
          <Review key={review.project ?? ''} project={review.project} />
        ) : (
          <KnowledgeList query={knowledge?.query} />
        )}
      </div>
    </div>
  );
}

function ModulesLink({ id }: { id: string }) {
  if (!useWide()) return null;
  return (
    <a className="graph-toggle" href={`#/world/graph/repository/${encodeURIComponent(id)}/modules`}>
      Modules as a graph
    </a>
  );
}

function WorldGraphLink() {
  if (!useWide()) return null;
  return (
    <p>
      <a className="graph-toggle" href="#/world/graph">
        Show the world as a graph
      </a>
    </p>
  );
}

function NewProject() {
  const [name, setName] = useState('');
  const [path, setPath] = useState('');
  return (
    <details className="form">
      <summary>New project</summary>
      <label>
        Name
        <input value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <FolderField label="Root path on the computer running Archeus" value={path} onChange={setPath} />
      <ActionButton
        label="Create project"
        scope="admin"
        disabled={name.trim() && path.trim() ? null : 'Give a name and a root path.'}
        run={(key) => api.createProject(send(), { name, root_paths: [path], idempotency_key: key })}
        sig={tupleKey(name, path)}
        reread={[paths.listProjects()]}
      />
    </details>
  );
}

const HIDE_SAYS = 'It leaves the lists and pickers only. Its missions, sessions, files and rules go on, and anything that needs you is still shown.';

function HideProject({ project }: { project: Project }) {
  const hidden = !!project.hidden_at;
  return (
    <ActionButton
      key={String(hidden)}
      label={hidden ? 'Show again' : 'Hide project'}
      scope="control"
      confirm={hidden ? undefined : HIDE_SAYS}
      run={(key) => api.hideProject(send(), project.id, { hidden: !hidden, idempotency_key: key })}
      reread={[paths.listProjects(), paths.getProject(project.id)]}
    />
  );
}

const WIDENS_SAYS = 'Archeus and its agents may work in that folder too: sessions can be started in it and its repositories are watched. Missions still run in the first folder.';

function AddFolder({ project }: { project: Project }) {
  const [path, setPath] = useState('');
  return (
    <details className="form">
      <summary>Add a folder</summary>
      <FolderField label="Folder on the computer running Archeus" value={path} onChange={setPath} />
      <ActionButton
        label="Add folder"
        scope="admin"
        disabled={path.trim() ? null : 'Give a folder.'}
        confirm={WIDENS_SAYS}
        stepUp // a network folder added from a paired device (Q522)
        run={(key, pin) => api.addProjectFolder(send(), project.id, { path, expected_version: project.version, idempotency_key: key, step_up: pin })}
        sig={tupleKey(path)}
        reread={[paths.listProjects(), paths.getProject(project.id)]}
        onDone={() => setPath('')}
      />
    </details>
  );
}

const REMOVE_FOLDER_SAYS = 'Archeus stops watching this folder and no longer lists or uses its repositories. Nothing on disk is touched, and their history is kept. A running session is not stopped.';
const FIRST_FOLDER_SAYS = 'New missions will run in this folder, and its instructions are the ones read. A running session is not stopped.';

function Folders({ project }: { project: Project }) {
  if (project.root_paths.length < 2) return null;
  const body = (path: string, key: string) => ({ path, expected_version: project.version, idempotency_key: key });
  const reread = [paths.listProjects(), paths.getProject(project.id), paths.getProjectClaudeMd(project.id), paths.getLoadedClaudeMd(project.id)];
  return (
    <details className="form">
      <summary>Folders</summary>
      <p className="hint">New missions run in the first folder, and its instructions are the ones read. To remove it, make another folder the first one.</p>
      <ul className="list">
        {project.root_paths.map((root, i) => (
          <li key={root}>
            <span className="mono">{root}</span>
            {i === 0 ? ' (first)' : (
              <div className="facts">
                <ActionButton label="Make this the first folder" scope="admin" confirm={FIRST_FOLDER_SAYS} reread={reread}
                  run={(key) => api.setFirstProjectFolder(send(), project.id, body(root, key))} />
                <ActionButton label="Remove folder" scope="admin" confirm={REMOVE_FOLDER_SAYS} reread={reread}
                  run={(key) => api.removeProjectFolder(send(), project.id, body(root, key))} />
              </div>
            )}
          </li>
        ))}
      </ul>
    </details>
  );
}

export function ProjectPage({ id }: { id: string }) {
  const p = useRead<Project>(paths.getProject(id));
  const changed = useChanged();
  return (
    <div className="view">
      <Loadable snap={p} what="the project">
        {(x) => (
          <>
            <h1 tabIndex={-1}>{x.name}</h1>
            <Fresh snap={p} />
            <Details rows={[['Project id', x.id], ['Workspace id', x.workspace_id as string | undefined]]} />
            <p>
              <a href={href({ view: 'work', project: x.id })}>Its missions in Work</a> · roots <span className="mono">{x.root_paths.join(', ')}</span>
            </p>
            {x.hidden_at ? <p className="hint">Hidden: it is left out of the lists and pickers. Nothing else changed.</p> : null}
            <HideProject project={x} />
            <AddFolder key={'folder:' + x.id} project={x} />
            <Folders key={'folders:' + x.id} project={x} />
            <NewSession key={x.id} project={x} />
            <ProjectPrivacy key={'private:' + x.id} project={x} />
            <ProjectDefaults key={'defaults:' + x.id} project={x} />
            <Known project={x.id} />
            {(x.repositories ?? []).map((r) => (
              <Section key={r.id} title={`${r.kind} · ${r.path}`} changed={changed('repository', r.id)}>
                <div className="facts">
                  <StateBadge machine="architecture" state={r.architecture_state} />
                  <ModulesLink id={r.id} />
                </div>
                <Details rows={[['Repository id', r.id], ['Last inspected revision (git)', r.last_revision as string | undefined]]} />
                {(r.findings ?? []).length ? (
                  <table className="grid">
                    <caption className="sr">Constraint findings</caption>
                    <thead>
                      <tr>
                        <th scope="col">Constraint</th>
                        <th scope="col">Status</th>
                        <th scope="col">Why</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(r.findings ?? []).map((f) => (
                        <tr key={f.constraint_id} data-status={f.status}>
                          <td>{f.constraint}</td>
                          <td>{f.status}</td>
                          <td>
                            {f.reason ? <Prose text={f.reason} /> : '—'}
                            {f.violations.length ? (
                              <ul className="list mono">
                                {f.violations.slice(0, 10).map((v, i) => (
                                  <li key={i}>{v.join(' → ')}</li>
                                ))}
                              </ul>
                            ) : null}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <Empty>No declared constraint has been checked here.</Empty>
                )}
                <Inspections repo={r.id} />
                <Worktrees repo={r.id} />
              </Section>
            ))}
            <ProjectInstructions id={x.id} root={x.root_paths[0] ?? ''} />
            <DeclareConstraint project={x.id} />
          </>
        )}
      </Loadable>
    </div>
  );
}

function Inspections({ repo }: { repo: string }) {
  const s = useRead<InspectionList>(paths.listInspections(repo, { limit: 5 }));
  return (
    <details>
      <summary>Recent inspections</summary>
      <Loadable snap={s} what="the inspections">
        {(l) => (
          <ul className="list">
            {l.inspections.map((i) => (
              <li key={i.id}>
                <StateBadge machine="repository_inspection" state={i.state} /> {i.inspected_at ? `inspected ${ago(String(i.inspected_at))}` : `attempt ${i.attempts}`}
                {i.failure ? <> — <Prose text={i.failure} /></> : null}
                <Details rows={[['Inspection id', i.id], ['Revision inspected (git)', i.revision]]} />
              </li>
            ))}
          </ul>
        )}
      </Loadable>
    </details>
  );
}

function DeclareConstraint({ project }: { project: string }) {
  const [text, setText] = useState('');
  return (
    <details className="form">
      <summary>Declare an architecture constraint</summary>
      <label>
        The rule, in words (a checkable rule needs a kind and spec; the CLI takes those)
        <input value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      <ActionButton
        label="Declare"
        scope="control"
        disabled={text.trim() ? null : 'Write the rule first.'}
        run={(key) => api.declareConstraint(send(), project, { statement: text, idempotency_key: key })}
        sig={text}
        reread={[paths.getProject(project)]}
      />
    </details>
  );
}

/** What Archeus believes about one project and what waits for the person. */
function Known({ project }: { project: string }) {
  const s = useRead<KnowledgeList>(paths.listKnowledge({ project }));
  const link = (n: Num) =>
    n.n ? (
      <a key={n.state} href={knowledgeHref({ project, state: n.state, type: n.type })}>
        {n.words}
      </a>
    ) : (
      <span key={n.state}>{n.words}</span>
    );
  return (
    <Section title="What Archeus knows">
      <Fresh snap={s} />
      <Loadable snap={s} what="the knowledge">
        {(l) => {
          if (!l.knowledge.length) return <Empty>Nothing known yet.</Empty>;
          const k = knownNumbers(l.knowledge, Date.now());
          return (
            <>
              <div className="facts">{k.all.map(link)}</div>
              {k.types.length ? (
                <ul className="list">
                  {k.types.map((t) => (
                    <li key={t.type} className="facts" data-type={t.type}>
                      <span className="tag">{t.type.toLowerCase()}</span>
                      {t.nums.map(link)}
                    </li>
                  ))}
                </ul>
              ) : null}
              {l.knowledge.some((x) => x.state === 'CANDIDATE') ? (
                <p>
                  <a href={href({ view: 'world', review: true, project })}>Review what waits</a>
                </p>
              ) : null}
            </>
          );
        }}
      </Loadable>
      <p className="hint">Rules that hold everywhere are not counted here.</p>
      <GraphLink kind="project" id={project} />
    </Section>
  );
}

function KnowledgeList({ query }: { query?: string }) {
  const f = filterFromQuery(query);
  // the filters live in the address, so a number can link to them
  const set = (part: Partial<KnowledgeFilter>) => (location.hash = knowledgeHref({ ...f, ...part }));
  const s = useRead<KnowledgeList>(paths.listKnowledge(coreQuery(f)));
  const changed = useChanged();
  const projects = useRead<ProjectList>(paths.listProjects());
  const one = f.project && f.project !== NO_PROJECT ? f.project : undefined;
  const waiting = useRead<KnowledgeList>(paths.listKnowledge({ state: 'CANDIDATE', ...(one ? { project: one } : {}) }));
  return (
    <>
      <p>
        <a href={href({ view: 'world', review: true, project: one })}>To review{waiting.data ? ` · ${waiting.data.knowledge.length}` : ''}</a>
      </p>
      <label className="filter">
        Project
        <select value={f.project} onChange={(e) => set({ project: e.target.value })}>
          <option value="">All projects</option>
          <option value={NO_PROJECT}>{NO_PROJECT_WORDS}</option>
          {(projects.data?.projects ?? []).filter((p) => !p.hidden_at || p.id === f.project).map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </label>
      <label className="filter">
        State
        <select value={f.state} onChange={(e) => set({ state: e.target.value })}>
          <option value="">all</option>
          {KNOWLEDGE_STATES.map((x) => (
            <option key={x} value={x}>
              {x === 'PAST' ? PAST_WORDS : x.toLowerCase()}
            </option>
          ))}
        </select>
      </label>
      <label className="filter">
        Type
        <select value={f.type} onChange={(e) => set({ type: e.target.value })}>
          <option value="">all</option>
          {KNOWLEDGE_TYPES.map((x) => (
            <option key={x} value={x}>
              {x.toLowerCase()}
            </option>
          ))}
        </select>
      </label>
      <Fresh snap={s} />
      <Loadable snap={s} what="the knowledge">
        {(l) => {
          const items = filterItems(l.knowledge, f, Date.now());
          return items.length ? (
            <ul className="rows">
              {items.map((k) => (
                <li key={k.id} className="row-item" data-knowledge={k.id} data-inactive={['SUPERSEDED', 'RETRACTED', 'EXPIRED'].includes(k.state) ? '' : undefined} {...thread(changed('knowledge_item', k.id))}>
                  <a className="row-link" href={objectHref('knowledge_item', k.id)}>
                    <StateBadge machine="knowledge_item" state={k.state} />
                    <span className="title">{k.title}</span>
                    <Changed on={changed('knowledge_item', k.id)} />
                    <span className="tag">{k.type.toLowerCase()}</span>
                    <span className="status">{String(k.source_kind ?? '')}</span>
                  </a>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>{f.project || f.state || f.type ? 'Nothing matches these filters.' : 'Nothing known yet.'}</Empty>
          );
        }}
      </Loadable>
    </>
  );
}

export function KnowledgeInspector({ id, tab, onTab }: { id: string; tab?: string; onTab: (t: string) => void }) {
  const s = useRead<KnowledgeDetail>(paths.getKnowledge(id));
  const current = tab && INSPECTOR_TABS.knowledge_item.includes(tab) ? tab : 'detail';
  const reread = [paths.listKnowledge(), paths.attentionItems()];
  const changed = useChanged();
  return (
    <Loadable snap={s} what="the knowledge item">
      {(k) => (
        <div className="inspector-body">
          <header className="insp-head">
            <h1 tabIndex={-1}>{String(k.title ?? 'Knowledge item')}</h1>
            <div className="meta">
              <StateBadge machine="knowledge_item" state={k.state} />
              <span className="tag">{String(k.type ?? '').toLowerCase()}</span>
              <Fresh snap={s} />
            </div>
            <div className="row actions">
              {k.state === 'CANDIDATE' ? (
                <>
                  <ActionButton label="Confirm" scope="control" kind="primary" run={(key) => api.confirmKnowledge(send(), id, { idempotency_key: key, expected_version: Number(k.version) })} reread={reread} />
                  <ActionButton label="Reject" scope="control" run={(key) => api.rejectKnowledge(send(), id, { idempotency_key: key, expected_version: Number(k.version) })} reread={reread} />
                </>
              ) : null}
              {k.state === 'CONFIRMED' ? (
                <ActionButton label="Retract" scope="control" kind="danger" confirm="Retract this item: it stops being used as context. The row and its provenance are kept." run={(key) => api.retractKnowledge(send(), id, { idempotency_key: key, expected_version: Number(k.version) })} reread={reread} />
              ) : null}
            </div>
            <Forget key={k.id} id={k.id} />
            <Details
              rows={[
                ['Knowledge item id', k.id],
                ['Source (id)', (k.source_ref as { id?: string } | null | undefined)?.id],
                ['Produced by route decision (id)', k.route_decision_id as string | undefined],
                ...k.chain.map((c, i): [string, string] => [`Version ${i + 1} id`, c]),
              ]}
            />
          </header>
          <Tabs label="Knowledge item" current={current} onSelect={onTab} tabs={INSPECTOR_TABS.knowledge_item.map((t) => ({ id: t, label: TAB_LABEL[t] }))} />
          <div role="tabpanel" id={`panel-${current}`} aria-labelledby={`tab-${current}`} className="panel">
            {current === 'detail' ? (
              <>
                <p className="prose">{String(k.text ?? '')}</p>
                <KV
                  rows={[
                    ['Origin', String(k.origin ?? '—')],
                    ['Source', <SourceRef k={k} />],
                    ['Observed', ago(k.observed_at as string | null)],
                    ['Produced by (route)', k.route_decision_id ? <a href={objectHref('route_decision', String(k.route_decision_id))}>a model call</a> : 'the user or a deterministic pass'],
                  ]}
                />
                <Section title="Supersession chain (oldest first)">
                  <ol className="list">
                    {k.chain.map((c) => (
                      <li key={c} {...thread(changed('knowledge_item', c))}>
                        {c === id ? <strong>this item</strong> : <a href={objectHref('knowledge_item', c)}><RefLabel kind="knowledge_item" id={c} /></a>}
                        <Changed on={changed('knowledge_item', c)} />
                      </li>
                    ))}
                  </ol>
                </Section>
              </>
            ) : (
              <Relations of={{ kind: 'knowledge_item', id: k.id }} />
            )}
          </div>
        </div>
      )}
    </Loadable>
  );
}

const MODES = {
  retract: 'Stop using it — the item and its provenance are kept (retract)',
  purge: 'Erase its content — only a tombstone with its provenance is kept (purge)',
} as const;

/** What a forget would change, in words, from Core's dry run. */
export function forgetWords(f: Forgotten): string[] {
  return f.changes.map((c) => {
    const to = c.to !== c.from ? `it stops being used as context (${String(c.from).toLowerCase()} → ${String(c.to).toLowerCase()})` : null;
    return [to, c.purge ? 'its content is erased; its provenance stays' : null].filter(Boolean).join('; ');
  });
}

/** Forget (rulebook §13): Core's one forget entry point. The preview is Core's
 * own dry run — it changes nothing — and Forget sends the same selector and
 * mode for real, behind a confirmation. No undo is offered: a retracted item
 * stays retracted and a purged one keeps only its tombstone (P16 §18.3). */
function Forget({ id }: { id: string }) {
  const [mode, setMode] = useState<keyof typeof MODES>('retract');
  const [preview, setPreview] = useState<{ mode: string; out: Forgotten } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const conn = useConn();
  const { can } = useMe();
  const why = !can('control') ? 'This client does not hold the “control” scope.' : !canCommand(conn.conn) ? 'Not connected — nothing is sent while reconnecting.' : null;
  const shown = preview?.mode === mode ? preview.out : null;
  async function dryRun() {
    setErr(null);
    try {
      setPreview({ mode, out: await api.forgetKnowledge(send(), { selector: { ids: [id] }, mode, dry_run: true, idempotency_key: newKey() }) });
    } catch (e) {
      setErr(e instanceof CoreError ? explain(e) : 'The preview failed. Nothing was changed.');
    }
  }
  return (
    <details className="form forget" data-forget="">
      <summary>Forget…</summary>
      <fieldset>
        <legend>How to forget it</legend>
        {(Object.keys(MODES) as (keyof typeof MODES)[]).map((m) => (
          <label key={m} className="check">
            <input type="radio" name={`forget-${id}`} value={m} checked={mode === m} onChange={() => setMode(m)} /> {MODES[m]}
          </label>
        ))}
      </fieldset>
      <button type="button" className="btn secondary" disabled={!!why} title={why ?? undefined} onClick={() => void dryRun()}>
        See what would change
      </button>
      {why ? <span className="why">{why}</span> : null}
      {err ? <p className="err" role="alert">{err}</p> : null}
      {shown ? (
        <div role="status" data-forget-preview="">
          {shown.changes.length ? (
            <>
              <p>Forgetting would change {shown.changes.length === 1 ? 'this item' : `${shown.changes.length} items`}:</p>
              <ul className="list">
                {forgetWords(shown).map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </>
          ) : (
            <p>Nothing would change: it is already forgotten this way.</p>
          )}
        </div>
      ) : null}
      <ActionButton
        label="Forget"
        scope="control"
        kind="danger"
        disabled={!shown ? 'See what would change first.' : !shown.changes.length ? 'Nothing would change.' : null}
        confirm={`Forget it: ${mode === 'purge' ? 'its content is erased and only a tombstone with its provenance is kept' : 'it stops being used as context'}. This cannot be undone.`}
        run={(key) => api.forgetKnowledge(send(), { selector: { ids: [id] }, mode, dry_run: false, idempotency_key: key })}
        reread={[paths.listKnowledge(), paths.attentionItems()]}
        onDone={() => setPreview(null)}
      />
    </details>
  );
}

/** Where a knowledge item came from: the object it was learnt from, named. */
export function SourceRef({ k }: { k: KnowledgeDetail }) {
  const ref = k.source_ref as { kind: string; id: string } | null | undefined;
  if (!ref) return <>{String(k.source_kind ?? '—')}</>;
  return (
    <>
      {String(k.source_kind ?? '')}{' '}
      <a href={objectHref(ref.kind, ref.id)}>
        <RefLabel kind={ref.kind} id={ref.id} />
      </a>
    </>
  );
}
