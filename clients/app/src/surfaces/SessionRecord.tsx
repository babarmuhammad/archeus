// P22: what a user does with a session's record: name it, take it out of the
// list, delete it, read what was said, and save that to a file.
import { useEffect, useId, useRef, useState } from 'react';
import { api, paths, type Created, type Session, type SessionFileDiff, type SessionFileVersions, type SessionTranscript } from '../api/generated.ts';
import { useRead } from '../data/cache.ts';
import { send } from '../data/core.ts';
import { CoreError } from '../api/transport.ts';
import { explain, tupleKey } from '../data/commands.ts';
import { ActionButton, Empty, Loadable, Skeleton, useMe } from '../components/ui.tsx';
import { objectHref } from '../nav/destinations.ts';
import { pressed } from '../nav/keys.ts';
import { missionFrom, startsMission } from '../state/sessions.ts';
import { readTranscript, transcriptMarkdown, transcriptNote } from '../state/transcript.ts';

export const sessionTitle = (x: Session) => x.title || `${x.harness_id} session`;
export const ONLY_ENTRY = 'Removed this entry only. The conversation stays, because another entry uses it.';

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

export function SessionCuration({ x, onOnlyEntry }: { x: Session; onOnlyEntry: () => void }) {
  const [title, setTitle] = useState(x.title ?? '');
  const archived = !!x.archived_at;
  const reread = [paths.listSessions()];
  return (
    <>
      <ActionButton
        key={String(archived)}
        label={archived ? 'Restore to the list' : 'Archive'}
        scope="control"
        run={(key) => api.archiveSession(send(), x.id, { archived: !archived, idempotency_key: key })}
        reread={reread}
      />
      {archived ? <p className="hint">Archived: it is left out of the session list. Nothing was deleted.</p> : null}
      {/* not a <form>: Enter in its one field would reload the page */}
      <details className="form">
        <summary>Rename…</summary>
        <label>
          Name (empty goes back to the harness name)
          <input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <ActionButton
          label="Save name"
          scope="control"
          run={(key) => api.renameSession(send(), x.id, { title: title.trim() || null, idempotency_key: key })}
          sig={title}
          reread={reread}
        />
      </details>
      <ActionButton
        label="Delete session"
        scope="admin"
        kind="danger"
        disabled={x.state === 'OPEN' ? 'Close the session first.' : null}
        confirm={`Delete “${sessionTitle(x)}” (${x.id})? ${
          x.shared_conversation
            ? 'Only this entry is removed. The conversation stays, because another entry uses it.'
            : 'Its conversation file on this computer is removed; so is the folder of the same name (subagents, tool results and anything else in it). Close its terminal first.'
        } This cannot be undone. Missions and their history stay.`}
        run={(key) => api.deleteSession(send(), x.id, { expected_version: x.version!, only_entry: !!x.shared_conversation, idempotency_key: key })}
        onDone={(out) => (out as Session).only_entry && onOnlyEntry()}
        reread={[...reread, paths.getSession(x.id)]}
      />
      {x.delete_error ? <p className="unavailable" role="status">The last delete did not finish: {x.delete_error}</p> : null}
    </>
  );
}

/** A new mission that is handed what this session knows. Naming a session is left
 * to `admin`, as in the routing preferences. */
export function StartMission({ x }: { x: Session }) {
  const { can } = useMe();
  return startsMission(x) && can('admin') ? <StartForm x={x} /> : null;
}

function StartForm({ x }: { x: Session }) {
  const [goal, setGoal] = useState('');
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();
  const name = 'Start a mission from this session';
  const [sending, setSending] = useState(false);
  // The mission is made whatever closes the dialog, so it stays until Core answers.
  // On the window: the disabled button drops focus out of the dialog.
  useEffect(() => {
    if (!sending) return;
    const stay = (e: KeyboardEvent) => pressed('app', e.key) === 'close' && e.preventDefault();
    addEventListener('keydown', stay, true);
    return () => removeEventListener('keydown', stay, true);
  }, [sending]);
  return (
    <div>
      <button type="button" className="btn secondary" aria-haspopup="dialog" onClick={() => dialog.current?.showModal()}>
        {name}
      </button>
      <dialog ref={dialog} className="confirm" aria-labelledby={id + 'h'} aria-describedby={id + 'd'} onCancel={(e) => sending && e.preventDefault()}>
        <h2 id={id + 'h'}>{name}</h2>
        {/* not a <form>: Enter in the goal is a new line */}
        <div className="form">
          <p>
            From <strong>{sessionTitle(x)}</strong>
          </p>
          <p className="hint" id={id + 'd'}>
            This conversation stays as it is. The new mission gets a session of its own,{' '}
            {x.mission_id
              ? 'which is told where this session’s mission stands, not what was said here.'
              : 'which starts from what this one knows. Of a very long conversation, only the last part is read.'}{' '}
            The mission starts as soon as you send it.
          </p>
          <label>
            Goal
            <textarea rows={4} value={goal} maxLength={10000} onChange={(e) => setGoal(e.target.value)} />
          </label>
        </div>
        <div className="row">
          <button type="button" className="btn secondary" disabled={sending} onClick={() => dialog.current?.close()}>
            Cancel
          </button>
          <ActionButton
            label="Start mission"
            scope="admin"
            kind="primary"
            disabled={goal.trim() ? null : 'Write the goal first.'}
            run={(key) => {
              setSending(true);
              return api.createMission(send(), missionFrom(x, goal, key)).finally(() => setSending(false));
            }}
            sig={tupleKey(x.id, goal.trim())}
            onDone={(out) => {
              dialog.current?.close();
              location.hash = objectHref('mission', (out as Created).id);
            }}
            reread={[paths.listMissions()]}
          />
        </div>
      </dialog>
    </div>
  );
}

export function Transcript({ x }: { x: Session }) {
  const { me, can } = useMe();
  if (!me) return <Skeleton what="this client" />;
  if (!can('control')) return <Empty>This client does not hold the “control” scope, so it cannot read what was said.</Empty>;
  return <Messages x={x} />;
}

function Messages({ x }: { x: Session }) {
  const [offset, setOffset] = useState(0);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const t = useRead<SessionTranscript>(paths.sessionTranscript(x.id, { offset }));
  // the page shown stays until the next one is read, so focus has somewhere to go
  const last = useRef<SessionTranscript | undefined>(undefined);
  if (t.data) last.current = t.data;
  const list = useRef<HTMLOListElement>(null);
  const turn = (to: number) => {
    setOffset(to);
    list.current?.focus();
  };
  async function save() {
    setBusy(true);
    setNote('');
    try {
      const got = await readTranscript(send(), x.id);
      if (got.status === 'ok') download(`session-${x.id}.md`, transcriptMarkdown(sessionTitle(x), got));
      else setNote(transcriptNote(got.status));
    } catch (e) {
      setNote(`Nothing was exported: ${e instanceof CoreError ? explain(e) : String(e)}`);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Loadable snap={{ ...t, data: t.data ?? last.current }} what="the transcript">
        {(p) =>
          p.status !== 'ok' ? (
            <p className="unavailable" role="status">
              {transcriptNote(p.status)}
              {p.status === 'none' && x.execution_id ? <> <a href={objectHref('execution', String(x.execution_id), 'output')}>See the execution’s output</a>.</> : null}
            </p>
          ) : !p.total ? (
            <Empty>Nothing has been said in this session.</Empty>
          ) : (
            <>
              <p className="hint">
                Messages {p.offset + 1}–{p.offset + p.messages.length} of {p.total}. Tool calls and their output are not shown; secrets and home folders are masked.
                {p.omitted ? ` The first ${p.omitted} are not kept here.` : ''}
              </p>
              <button type="button" className="btn secondary" disabled={busy} onClick={() => void save()}>
                {busy ? 'Exporting…' : 'Export as Markdown'}
              </button>
              <ol className="transcript" ref={list} tabIndex={-1} aria-label="Messages">
                {p.messages.map((m, i) => (
                  <li key={p.offset + i}>
                    <h3>{m.role === 'user' ? 'You' : 'Assistant'}</h3>
                    <p>{m.text}</p>
                    {m.cut ? <p className="hint">This message was cut.</p> : null}
                  </li>
                ))}
              </ol>
              {p.offset > p.omitted || p.next_offset !== null ? (
                <div className="pager">
                  <button type="button" className="btn secondary" disabled={p.offset <= p.omitted} onClick={() => turn(Math.max(0, p.offset - 100))}>
                    Earlier
                  </button>
                  <button type="button" className="btn secondary" disabled={p.next_offset === null} onClick={() => turn(p.next_offset ?? 0)}>
                    Later
                  </button>
                </div>
              ) : null}
            </>
          )
        }
      </Loadable>
      {note ? <p className="unavailable" role="alert">{note}</p> : null}
    </>
  );
}

// The file versions the harness saved before its edits. Read only: nothing is restored here.
export function SavedFiles({ x }: { x: Session }) {
  const { me, can } = useMe();
  if (!me) return <Skeleton what="this client" />;
  if (!can('control')) return <Empty>This client does not hold the “control” scope, so it cannot read saved file versions.</Empty>;
  return (
    <>
      <h2>Saved file versions</h2>
      <Files x={x} />
    </>
  );
}

const NO_VERSIONS: Record<string, string> = {
  unsupported: 'This tool saves no file versions.',
  none: 'Core does not know which conversation this session is, so it has no saved versions to show.',
  no_folder: 'The account folder of this session is not on this computer.',
  gone: 'The session’s transcript is gone, so its saved versions cannot be named.',
  too_large: 'The session’s transcript is too large to read here.',
  unreadable: 'The saved versions could not be read.',
};

const NO_DIFF: Record<string, string> = {
  binary: 'Not a text file: its contents are not shown.',
  too_large: 'These versions are too large to compare here.',
  gone: 'The transcript or one of the two versions is no longer there.',
  unreadable: 'The two versions could not be compared.',
};

type SavedFile = SessionFileVersions['files'][number];
const stamp = (v: SavedFile['versions'][number]) => `v${v.v}, ${new Date(v.mtime * 1000).toLocaleString()}`;

function Files({ x }: { x: Session }) {
  const s = useRead<SessionFileVersions>(paths.sessionFileVersions(x.id));
  const [open, setOpen] = useState('');
  return (
    <Loadable snap={s} what="the saved file versions">
      {(d) =>
        d.status !== 'ok' ? (
          <p className="unavailable" role="status">{NO_VERSIONS[d.status]}</p>
        ) : !d.recognised ? (
          <p className="unavailable" role="status">
            {d.orphans} files have saved versions, but Archeus cannot tell which files they are, so nothing is shown.
          </p>
        ) : !d.files.length ? (
          <Empty>No versions saved for this session.</Empty>
        ) : (
          <>
            <p className="hint">
              Read only: nothing is restored here. Secrets and home folders are masked.
              {d.orphans ? ` ${d.orphans} more saved files cannot be named and are not listed.` : ''}
            </p>
            <ul className="saved-files">
              {d.files.map((f) => (
                <li key={f.id}>
                  <button type="button" className="btn secondary mono" aria-expanded={open === f.id} onClick={() => setOpen(open === f.id ? '' : f.id)}>
                    {f.name}
                  </button>
                  <p className="hint">{f.versions.map(stamp).join(' · ')}</p>
                  {open === f.id ? <Versions sid={x.id} file={f} /> : null}
                </li>
              ))}
            </ul>
          </>
        )
      }
    </Loadable>
  );
}

function Versions({ sid, file }: { sid: string; file: SavedFile }) {
  const held = file.versions.map((v) => v.v);
  const [from, setFrom] = useState<number | null>(null);
  const [to, setTo] = useState<number | null>(null);
  if (held.length < 2) return <Empty>Only one version is saved, so there is nothing to compare.</Empty>;
  // until a choice is made, the last two: a session still running adds versions
  const a = from ?? held[held.length - 2];
  const b = to ?? held[held.length - 1];
  const pick = (label: string, value: number, set: (v: number) => void) => (
    <label>
      {label}
      <select value={value} onChange={(e) => set(Number(e.target.value))}>
        {file.versions.map((v) => (
          <option key={v.v} value={v.v}>{stamp(v)}</option>
        ))}
      </select>
    </label>
  );
  return (
    <>
      <div className="pick">
        {pick('From version', a, setFrom)}
        {pick('To version', b, setTo)}
      </div>
      <Diff sid={sid} file={file.id} from={a} to={b} />
    </>
  );
}

const SIGN = { add: '+', del: '-', context: ' ', hunk: '', note: '' };

export function DiffLines({ lines, label }: { lines: SessionFileDiff['lines']; label: string }) {
  return (
    <ol className="diff" aria-label={label}>
      {lines.map((l, i) => (
        <li key={i} className={l.kind}>
          <span>{SIGN[l.kind]}</span>
          <span>{l.text}</span>
        </li>
      ))}
    </ol>
  );
}

function Diff({ sid, file, from, to }: { sid: string; file: string; from: number; to: number }) {
  const s = useRead<SessionFileDiff>(paths.sessionFileDiff(sid, { file, from_v: from, to_v: to }));
  return (
    <Loadable snap={s} what="the changes">
      {(d) =>
        d.status !== 'ok' ? (
          <p className="unavailable" role="status">{NO_DIFF[d.status]}</p>
        ) : !d.lines.length ? (
          <Empty>
            {d.masked_only
              ? 'The only changes are inside masked values.'
              : d.line_endings_changed
                ? 'Only the line endings changed.'
                : 'No difference between these two versions.'}
          </Empty>
        ) : (
          <>
            {d.line_endings_changed ? <p className="hint">The line endings changed too. They are not marked below.</p> : null}
            <DiffLines lines={d.lines} label={`Differences between v${from} and v${to}`} />
            {d.cut_lines ? <p className="hint">{d.cut_lines} long lines were cut.</p> : null}
            {d.omitted ? <p className="hint">{d.omitted} more lines of this diff are not shown.</p> : null}
          </>
        )
      }
    </Loadable>
  );
}
