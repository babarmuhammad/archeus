// A repository's git worktrees, listed, compared and merged (inventory row 47).
// Core judges every folder; nothing here names a path to it.
import { useEffect, useState } from 'react';
import { api, paths, type Worktree, type WorktreeDiff, type WorktreeList, type WorktreeMergePreview, type WorktreeReview } from '../api/generated.ts';
import { store, useRead } from '../data/cache.ts';
import { send } from '../data/core.ts';
import { objectHref } from '../nav/destinations.ts';
import { ago } from '../state/present.ts';
import { ActionButton, Empty, Loadable, RefLabel, StateBadge, useMe } from '../components/ui.tsx';
import { DiffLines } from './SessionRecord.tsx';

const STATE: Record<string, string> = {
  bare: 'Bare: it has no files of its own.',
  gone: 'The folder is gone.',
  network: 'On a network path, so it is not looked into.',
  link: 'Behind a junction or link, so it is not looked into.',
  unreadable: 'Git could not read it.',
  windows_only: 'Archeus reads worktrees on Windows only for now.',
  timed_out: 'Not read: the time limit was reached.',
  too_large: 'Too large to read: more than Archeus looks through.',
};
const LIST_STATUS: Record<string, string> = {
  missing: 'The repository folder is gone.',
  network: 'This repository is on a network path, or one of its stores is, so it is not looked into.',
  link: 'This repository is behind a junction or link, so it is not looked into.',
  unreadable: 'Git’s records of this repository could not be read.',
  alternates: 'This repository borrows objects from another one (alternates), so it is not looked into.',
  too_large: 'Too large to read: more than Archeus looks through.',
};
const NO_DIFF: Record<string, string> = {
  ...LIST_STATUS,
  ...STATE,
  unborn: 'It has no commit yet, so there is no branch to compare.',
  main: 'This is the main worktree: there is nothing to compare its branch with.',
};
const OF = { working: 'Working tree, not staged', staged: 'Staged', branch: 'Branch against the main one' };
type Of = keyof typeof OF;

// nothing watches the folders: an answer kept from an earlier showing is read again (a
// first showing is read by useRead itself; each read is several git runs)
function useReadAgain(path: string) {
  useEffect(() => {
    if (store.snapshot(path).data !== undefined) void store.fetch(path);
  }, [path]);
}

export function Worktrees({ repo }: { repo: string }) {
  const { me, can } = useMe();
  if (!me) return null;
  return (
    <>
      <h3>Worktrees</h3>
      {can('control') ? <List repo={repo} /> : <p className="hint">This client does not hold the “control” scope, so it cannot read the worktrees.</p>}
    </>
  );
}

function List({ repo }: { repo: string }) {
  const path = paths.repositoryWorktrees(repo);
  const s = useRead<WorktreeList>(path);
  const [open, setOpen] = useState('');
  useReadAgain(path);
  return (
    <Loadable snap={s} what="the worktrees">
      {(d) =>
        d.status !== 'ok' ? (
          <p className="unavailable" role="status">{LIST_STATUS[d.status]}</p>
        ) : (
          <>
            <p className="hint">
              Nothing is removed here. Secrets and home folders are masked.{' '}
              <button type="button" className="btn secondary" disabled={s.pending} onClick={() => void store.fetch(path)}>
                Read again
              </button>
            </p>
            <p className="hint">New files not added yet are not counted here; a worktree’s working tree comparison names them.</p>
            {d.trees.length < 2 ? <Empty>This repository has no other worktree.</Empty> : null}
            <ul className="saved-files">
              {d.trees.map((t) => (
                <li key={t.id}>
                  <button type="button" className="btn secondary mono" aria-expanded={open === t.id} onClick={() => setOpen(open === t.id ? '' : t.id)}>
                    {t.name}
                  </button>
                  <Facts t={t} list={d} />
                  {open === t.id && !t.main ? <Merge repo={repo} tree={t.id} /> : null}
                  {open === t.id ? <Changes repo={repo} tree={t.id} /> : null}
                </li>
              ))}
            </ul>
            {d.trees_cut ? <p className="hint">Only the {d.bounds.trees} most recently used worktrees are listed.</p> : null}
            {d.time_cut ? <p className="hint">Reading stopped at {d.bounds.seconds} seconds, so some worktrees are not read.</p> : null}
            {d.overlaps_unknown.length ? <p className="hint">Git could not say what {d.overlaps_unknown.length === 1 ? 'one worktree' : `${d.overlaps_unknown.length} worktrees`} changed, so shared files may be missing.</p> : null}
          </>
        )
      }
    </Loadable>
  );
}

function Facts({ t, list }: { t: Worktree; list: WorktreeList }) {
  const words = [
    t.main ? 'main worktree' : '',
    t.unborn ? 'no commit yet' : t.detached ? `detached at ${t.head}` : t.branch ? `branch ${t.branch}` : '',
    t.changed === null ? '' : `${t.changed}${t.changed_cut ? ' or more' : ''} ${t.changed === 1 && !t.changed_cut ? 'file' : 'files'} changed`,
    t.ahead === null ? '' : `${t.ahead} ahead, ${t.behind} behind ${t.against === 'main' ? 'the main one' : 'its upstream'}`,
    t.locked ? 'locked' : '',
  ].filter(Boolean);
  const name = (id: string) => list.trees.find((x) => x.id === id)?.name ?? id;
  return (
    <>
      <p className="hint">{words.join(' · ')}</p>
      <p className="hint mono">{t.path}</p>
      {STATE[t.state] ? <p className="unavailable">{STATE[t.state]}</p> : null}
      {t.behind_links.length ? <p className="hint">Behind a link, not looked at: <span className="mono">{t.behind_links.join(', ')}</span></p> : null}
      {t.executions.map((e) => (
        <p key={e.id}>
          Archeus works here: <a href={objectHref('execution', e.id)}><RefLabel kind="execution" id={e.id} /></a> <StateBadge machine="execution" state={e.state} />
        </p>
      ))}
      {t.sessions.map((s) => (
        <p key={s.id}>
          Open session here: <a href={objectHref('session', s.id)}>{s.title || <RefLabel kind="session" id={s.id} />}</a>
        </p>
      ))}
      {list.overlaps
        .filter((o) => o.a === t.id || o.b === t.id)
        .map((o) => (
          <p key={`${o.a} ${o.b}`}>
            Changed the same {o.count === 1 ? 'file' : `${o.count} files`} as {name(o.a === t.id ? o.b : o.a)}: <span className="mono">{o.files.join(', ')}</span>
            {o.count > o.files.length ? ` and ${o.count - o.files.length} more` : ''}
          </p>
        ))}
    </>
  );
}

// what a model said about the changes: text to read, nothing here acts on it
function Reviewed({ asked }: { asked: WorktreeReview }) {
  const r = asked.review;
  return (
    <section aria-label="Review">
      {asked.says ? <p className={asked.state === 'pending' ? 'hint' : 'unavailable'} role="status">{asked.says}</p> : null}
      {asked.withheld ? <p className="hint" role="status">{asked.withheld.says} Made {ago(asked.withheld.at)}.</p> : null}
      {r ? (
        <>
          {asked.withheld ? <p className="hint">The newest review made without the rules:</p>
            : asked.state === 'ok' ? null : <p className="hint">The review before that:</p>}
          <p role="status">{r.summary}</p>
          <ul className="saved-files">
            {r.findings.map((f, i) => (
              <li key={i}>
                <p>
                  <strong>{f.severity}</strong> · {f.category} · confidence {f.confidence} ·{' '}
                  <span className="mono">{f.line === null ? f.file : `${f.file}:${f.line}`}</span>
                </p>
                <p>{f.summary}</p>
                {f.detail ? <p className="hint">{f.detail}</p> : null}
              </li>
            ))}
          </ul>
          {r.notes.map((n) => (
            <p key={n} className="hint">{n}</p>
          ))}
        </>
      ) : null}
    </section>
  );
}

// bringing a worktree's commits into the main one; Core says what it would do, or why not
function Merge({ repo, tree }: { repo: string; tree: string }) {
  const { can } = useMe();
  const [said, setSaid] = useState('');
  if (!can('admin')) return null;
  return (
    <>
      {said ? <p role="status">{said}</p> : null}
      <Mergeable repo={repo} tree={tree} onSaid={setSaid} />
    </>
  );
}

function Mergeable({ repo, tree, onSaid }: { repo: string; tree: string; onSaid: (s: string) => void }) {
  const path = paths.repositoryWorktreeMerge(repo, { tree });
  const s = useRead<WorktreeMergePreview>(path);
  useReadAgain(path);
  return (
    <Loadable snap={s} what="whether it can be merged">
      {(d) => (
        <>
          {d.why ? <p className="hint">{d.why}</p> : null}
          {d.status === 'ok' ? (
            <ActionButton
              label={`Merge into ${d.into}`}
              scope="admin"
              confirm={d.confirm}
              sig={`${d.head}:${d.into_head}`}
              reread={[paths.repositoryWorktrees(repo), path]}
              run={(key) => api.mergeWorktree(send(), repo, { tree, head: d.head, into: d.into, into_head: d.into_head, idempotency_key: key })}
              onDone={(out) => onSaid((out as { says: string }).says)}
            />
          ) : null}
        </>
      )}
    </Loadable>
  );
}

function Changes({ repo, tree }: { repo: string; tree: string }) {
  const [of, setOf] = useState<Of>('working');
  return (
    <>
      <div className="pick">
        <label>
          Compare
          <select value={of} onChange={(e) => setOf(e.target.value as Of)}>
            {Object.entries(OF).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </select>
        </label>
      </div>
      <Compared repo={repo} tree={tree} of={of} />
    </>
  );
}

function Compared({ repo, tree, of }: { repo: string; tree: string; of: Of }) {
  const path = paths.repositoryWorktreeDiff(repo, { tree, of });
  const s = useRead<WorktreeDiff>(path);
  useReadAgain(path);
  return (
    <Loadable snap={s} what="the changes">
      {(d) =>
        d.status !== 'ok' ? (
          <>
            <p className="unavailable" role="status">{NO_DIFF[d.status] ?? 'The changes could not be read.'}</p>
            {d.review ? <Reviewed asked={d.review} /> : null}
          </>
        ) : (
          <>
            {d.lines.length ? <DiffLines lines={d.lines} label={OF[of]} /> : <Empty>Nothing changed in this comparison.</Empty>}
            {d.cut ? <p className="hint">The changes are too long to read whole; the last files are left out.</p> : null}
            {d.files_omitted ? <p className="hint">{d.files_omitted} files are not shown.</p> : null}
            {d.cut_lines ? <p className="hint">{d.cut_lines} long lines were cut.</p> : null}
            {d.omitted ? <p className="hint">{d.omitted} more lines of this diff are not shown.</p> : null}
            {d.lines.length ? (
              <>
                <p className="hint">A review is one model call of Archeus’s own, without tools, on this masked text. The project’s CLAUDE.md goes with it when this device holds the “admin” scope.</p>
                <ActionButton
                  label="Review these changes"
                  scope="control"
                  disabled={d.review?.state === 'pending' ? d.review.says : null}
                  reread={[path]}
                  run={(key) => api.reviewWorktree(send(), repo, { tree, of, idempotency_key: key })}
                />
              </>
            ) : null}
            {d.review ? <Reviewed asked={d.review} /> : null}
          </>
        )
      }
    </Loadable>
  );
}
