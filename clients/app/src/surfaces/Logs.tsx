// Logs (fyq1766): what Archeus did, newest first. An entry is its type, what it
// is about, who did it and when; what an event carries is not shown.
import { useCallback, useEffect, useState } from 'react';
import { paths, api, type EventPage, type Sync } from '../api/generated.ts';
import { CoreError } from '../api/transport.ts';
import { send } from '../data/core.ts';
import { useReads } from '../data/cache.ts';
import { explain } from '../data/commands.ts';
import { INSPECTOR_TABS, objectHref } from '../nav/destinations.ts';
import { eventWords, logWindow, ofKind, pageEvents, PAGE } from '../state/logs.ts';
import { ago, words } from '../state/present.ts';
import { own } from '../state/own.ts';
import { Empty, Section, Skeleton } from '../components/ui.tsx';

export function Logs() {
  // the head is read on opening, never from the cache: nothing re-reads /v1/sync as events arrive
  const [anchor, setAnchor] = useState<Sync | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [pages, setPages] = useState(1);
  const [kind, setKind] = useState('');
  const load = useCallback(() => {
    setFailed(null);
    api.sync(send()).then(
      (s) => {
        setAnchor(s);
        setPages(1);
      },
      (e) => setFailed(explain(e instanceof CoreError ? e : new CoreError(0, 'network', {}))),
    );
  }, []);
  // a tick later: on a cold deep link the app sets its sender after its children mount
  useEffect(() => {
    const t = setTimeout(load);
    return () => clearTimeout(t);
  }, [load]);

  const windows = anchor ? Array.from({ length: pages }, (_, n) => logWindow(anchor.head_seq, anchor.floor_seq, n)).filter((w) => w !== null) : [];
  const reads = useReads<EventPage>(windows.map((w) => paths.events({ after: w.after, limit: PAGE })));
  const loaded = reads.flatMap((r, i) => (r.data && windows[i] ? pageEvents(r.data.events, windows[i].upper) : []));
  const error = reads.find((r) => r.data === undefined && r.error)?.error;
  const waiting = !anchor || reads.length !== windows.length || reads.some((r) => r.data === undefined && !r.error);
  const shown = ofKind(loaded, kind);
  const kinds = [...new Set([...loaded.map((e) => e.subject.kind), ...(kind ? [kind] : [])])].sort();
  const older = !!anchor && !!logWindow(anchor.head_seq, anchor.floor_seq, pages);

  return (
    <Section
      title="Logs"
      actions={
        <button type="button" className="btn secondary" onClick={load}>
          Show newer
        </button>
      }
    >
      <p className="hint">What Archeus did, newest first. The progress ticks of running attempts are left out.</p>
      <div className="form">
        <label>
          Kind
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">All kinds</option>
            {kinds.map((k) => (
              <option key={k} value={k}>
                {words(k)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {failed || error ? (
        <p className="unavailable" role="alert">
          the log is unavailable: {failed ?? explain(error!)}
        </p>
      ) : null}
      {shown.length ? (
        <ol className="list" data-log="">
          {shown.map((e) => (
            <li key={e.seq} data-event={e.seq}>
              <strong>{eventWords(e)}</strong>{' '}
              {own(INSPECTOR_TABS, e.subject.kind) ? <a href={objectHref(e.subject.kind, e.subject.id)}>{words(e.subject.kind).toLowerCase()}</a> : <span>{words(e.subject.kind).toLowerCase()}</span>}
              <span className="hint">
                {' '}
                · by {words(e.actor.kind).toLowerCase()} · <time dateTime={e.at} title={e.at}>{ago(e.at)}</time>
              </span>
            </li>
          ))}
        </ol>
      ) : null}
      {waiting && !failed ? <Skeleton what="the log" /> : null}
      {!waiting && !failed && !error && !shown.length ? <Empty>{kind ? `Nothing of this kind in the ${loaded.length} entries loaded.` : older ? 'Nothing but progress ticks here: load older entries.' : 'Nothing has been recorded yet.'}</Empty> : null}
      {older && !waiting ? (
        <button type="button" className="btn secondary" onClick={() => setPages(pages + 1)}>
          Load older entries
        </button>
      ) : null}
    </Section>
  );
}
