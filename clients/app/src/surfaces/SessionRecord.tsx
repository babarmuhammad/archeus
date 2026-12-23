// P22: what a user does with a session's record: name it, take it out of the
// list, delete it, read what was said, and save that to a file.
import { useRef, useState } from 'react';
import { api, paths, type Session, type SessionTranscript } from '../api/generated.ts';
import { useRead } from '../data/cache.ts';
import { send } from '../data/core.ts';
import { CoreError } from '../api/transport.ts';
import { explain } from '../data/commands.ts';
import { ActionButton, Empty, Loadable, Skeleton, useMe } from '../components/ui.tsx';
import { objectHref } from '../nav/destinations.ts';
import { readTranscript, transcriptMarkdown, transcriptNote } from '../state/transcript.ts';

export const sessionTitle = (x: Session) => x.title || `${x.harness_id} session`;

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

export function SessionCuration({ x }: { x: Session }) {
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
        confirm={`Delete “${sessionTitle(x)}” (${x.id})? Its conversation file on this computer is removed; so is the folder of the same name (subagents, tool results and anything else in it). Close its terminal first. This cannot be undone. Missions and their history stay.`}
        run={(key) => api.deleteSession(send(), x.id, { expected_version: x.version!, idempotency_key: key })}
        reread={reread}
      />
      {x.delete_error ? <p className="unavailable" role="status">The last delete did not finish: {x.delete_error}</p> : null}
    </>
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
