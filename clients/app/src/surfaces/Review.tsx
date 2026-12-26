// "To review" (P22 row 24): what Archeus learned, one item after another, read
// in full and decided with one key or press.
import { useEffect, useRef, useState } from 'react';
import { paths, api, type KnowledgeDetail, type KnowledgeList, type ProjectList } from '../api/generated.ts';
import { send } from '../data/core.ts';
import { useRead } from '../data/cache.ts';
import { href, objectHref } from '../nav/destinations.ts';
import { ago } from '../state/present.ts';
import { beside, current, move, reviewKey, said, startReview, type How, type Queue } from '../state/review.ts';
import { ActionButton, Empty, Fresh, KV, Loadable, RefLabel, useMe } from '../components/ui.tsx';
import { SourceRef } from './World.tsx';

export function Review({ project }: { project?: string }) {
  const list = useRead<KnowledgeList>(paths.listKnowledge({ state: 'CANDIDATE', ...(project ? { project } : {}) }));
  const projects = useRead<ProjectList>(paths.listProjects());
  const [queue, setQueue] = useState<Queue | null>(null);
  const [spoken, setSpoken] = useState('');
  const box = useRef<HTMLDivElement>(null);
  const wantsFocus = useRef(false);
  // a press answers after its render: it must move the queue as it is by then
  const latest = useRef(queue);
  latest.current = queue;

  useEffect(() => {
    if (!queue && list.data && !list.pending) setQueue(startReview(list.data.knowledge));
  }, [queue, list.data, list.pending]);

  // coming from the Knowledge list the clicked link is gone and the view is the
  // same, so nothing else moves the focus
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => title.current?.focus(), []);

  useEffect(() => {
    function key(e: KeyboardEvent) {
      const what = reviewKey(e);
      // an open inspector or dialog is what the person is reading, not this item
      if (!what || location.hash.startsWith('#/o/') || document.querySelector('dialog[open]')) return;
      // the button's own press, so its scope, connection and busy rules apply
      box.current?.querySelector<HTMLButtonElement>(`[data-decide="${what}"] button`)?.click();
    }
    addEventListener('keydown', key);
    return () => removeEventListener('keydown', key);
  }, []);

  function advance(id: string, how: How, title?: string, state?: string) {
    const q = latest.current;
    if (!q || current(q) !== id) return;
    const next = (latest.current = move(q, id, how));
    wantsFocus.current = true;
    setQueue(next);
    setSpoken(said(how, next.order.length - next.pos, title, state));
  }
  const heading = (el: HTMLHeadingElement | null) => {
    if (el && wantsFocus.current) {
      wantsFocus.current = false;
      el.focus();
    }
  };

  const id = queue ? current(queue) : undefined;
  return (
    <div ref={box} data-review="">
      <p>
        <a href="#/world">All knowledge</a>
      </p>
      <h2 tabIndex={-1} ref={title}>
        To review
      </h2>
      <label className="filter">
        Project
        <select value={project ?? ''} onChange={(e) => (location.hash = href({ view: 'world', review: true, project: e.target.value || undefined }))}>
          <option value="">all</option>
          {(projects.data?.projects ?? []).filter((p) => !p.hidden_at || p.id === project).map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </label>
      <Fresh snap={list} />
      <p role="status" data-review-said="">
        {spoken}
      </p>
      {!queue ? (
        <Loadable snap={list} what="what waits for review">
          {() => null}
        </Loadable>
      ) : id ? (
        <>
          <p className="hint">{queue.order.length - queue.pos} to review</p>
          <Item key={id} id={id} advance={advance} heading={heading} />
        </>
      ) : queue.order.length ? (
        <>
          <h3 tabIndex={-1} ref={heading}>
            None is left
          </h3>
          {queue.skipped ? (
            <Empty>
              {queue.skipped === 1 ? '1 was skipped; it comes back' : `${queue.skipped} were skipped; they come back`} in the next review.
            </Empty>
          ) : null}
        </>
      ) : (
        <h3 tabIndex={-1} ref={heading}>
          Nothing waits to be reviewed
        </h3>
      )}
    </div>
  );
}

function Item({ id, advance, heading }: { id: string; advance: (id: string, how: How, title?: string, state?: string) => void; heading: (el: HTMLHeadingElement | null) => void }) {
  const s = useRead<KnowledgeDetail>(paths.getKnowledge(id));
  const { me, can } = useMe();
  // while this person's own press is in flight, the new state is theirs, not someone else's
  const deciding = useRef(false);
  const k = s.data;
  useEffect(() => {
    if (k && k.state !== 'CANDIDATE' && !deciding.current) advance(id, 'passed', String(k.title ?? ''), k.state);
  });
  const reread = [paths.getKnowledge(id), paths.listKnowledge(), paths.attentionItems()];
  const body = (key: string) => ({ idempotency_key: key, expected_version: Number(k?.version) });
  async function decide<T>(call: Promise<T>): Promise<T> {
    deciding.current = true;
    try {
      return await call;
    } catch (e) {
      deciding.current = false;
      throw e;
    }
  }
  const links = k ? beside(k) : [];
  return (
    <>
      <Loadable snap={s} what="the knowledge item">
        {(x) => (
          <>
            <h3 tabIndex={-1} ref={heading}>
              {String(x.title ?? 'Knowledge item')}
            </h3>
            <p className="prose">{String(x.text ?? '')}</p>
            <KV
              rows={[
                ['Type', String(x.type ?? '').toLowerCase()],
                ['Project', x.project_id ? <RefLabel kind="project" id={String(x.project_id)} /> : 'all projects'],
                ['Source', <SourceRef k={x} />],
                ['Observed', ago(x.observed_at as string | null)],
              ]}
            />
            <p>
              <a href={objectHref('knowledge_item', id)}>Open its page</a>
            </p>
            {links.map((l) => (
              <Beside key={l.id} id={l.id} how={l.how} />
            ))}
          </>
        )}
      </Loadable>
      <div className="row actions">
        {k && can('control') ? (
          <>
            <span data-decide="confirm">
              <ActionButton label="Confirm" shortcut="C" scope="control" kind="primary" sig={String(k.version)} run={(key) => decide(api.confirmKnowledge(send(), id, body(key)))} reread={reread} onDone={() => advance(id, 'confirmed')} />
            </span>
            <span data-decide="reject">
              <ActionButton label="Reject" shortcut="R" scope="control" sig={String(k.version)} run={(key) => decide(api.rejectKnowledge(send(), id, body(key)))} reread={reread} onDone={() => advance(id, 'rejected')} />
            </span>
          </>
        ) : null}
        <span data-decide="skip">
          <button type="button" className="btn secondary" aria-keyshortcuts="S" onClick={() => !deciding.current && advance(id, 'skipped')}>
            Skip<kbd aria-hidden="true"> S</kbd>
          </button>
        </span>
      </div>
      {me && !can('control') ? <p className="hint">This client does not hold the “control” scope, so it can skip but not decide.</p> : null}
      <p className="hint">
        A confirmed item can be retracted on its page. A rejected item cannot be brought back. Skip leaves it for the next review.
      </p>
    </>
  );
}

/** Only a confirmed item is in use, so only that is worth setting beside. */
function Beside({ id, how }: { id: string; how: 'replaces' | 'contradicts' }) {
  const s = useRead<KnowledgeDetail>(paths.getKnowledge(id));
  if (s.data?.state !== 'CONFIRMED') return null;
  return (
    <section className="section" data-beside={how}>
      <h4>{how === 'replaces' ? 'It would replace this confirmed item' : 'Marked as contradicting this confirmed item'}</h4>
      <p>
        <a href={objectHref('knowledge_item', id)}>{String(s.data.title ?? 'Knowledge item')}</a>
      </p>
      <p className="prose">{String(s.data.text ?? '')}</p>
      {how === 'replaces' ? <p className="hint">Confirming ends this one. Retracting the new item later does not bring it back.</p> : null}
    </section>
  );
}
