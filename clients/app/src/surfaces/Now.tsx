// Now (p16-design-gate §6.10, §5; ADR-0027 §4-5, rulebook §9): the operational
// surface — the state sentence, then at most seven blocks in ADR-0027's order:
// needs you, happening now, since you last looked, upcoming, recent decisions,
// the live map and the conversation. Composed from Core's reads (S5).
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { paths, api, type Approval, type ApprovalList, type AccountList, type CommandList, type Sync, type AutomationList, type Digest, type KnowledgeDetail, type KnowledgeList, type Message, type MessageList, type MissionList, type Mission, type RouteDecision, type RouteDecisionList, type Status } from '../api/generated.ts';
import { commandBody, keepAnswers, pickRow, readAnswerOf, readRows, sendSig, slashPrefix, slashRows, stepActive, type Picked } from '../data/slash.ts';
import { announce } from '../a11y/announce.ts';
import { send } from '../data/core.ts';
import { store, useRead } from '../data/cache.ts';
import { LiveMap } from '../graph/GraphView.tsx';
import { reducedMotion } from '../graph/loop.ts';
import { MAP_MIN_WIDTH, useWide } from '../graph/wide.ts';
import { objectHref } from '../nav/destinations.ts';
import { activeMissions, automationLine, mapSeeds, recentDecisions, scheduled, stateSentence, upcoming } from '../state/now.ts';
import { attemptIds } from '../state/orbit.ts';
import { seqOf } from '../api/stream.ts';
import { ago, attentionLabel, headerLine, stepUpBlocked, type Asked } from '../state/present.ts';
import { lineBetween, linksOf, messageHeard, targetOf, threadWords, type Ref } from '../state/thread.ts';
import { timeline } from '../state/timeline.ts';
import { ActionButton, Changed, Empty, Exactly, Fresh, Loadable, RefLabel, Section, StateBadge, refName, thread, useChanged } from '../components/ui.tsx';
import { AttentionView, MACHINE } from './Attention.tsx';
import { own } from '../state/own.ts';
import { MissionRow } from './Work.tsx';
import type { Attention as AttentionT } from '../api/generated.ts';
import { NOW_READS, asOf, type Kept } from '../data/snapshot.ts';
import { pressed } from '../nav/keys.ts';

// the messages a stream frame said arrived (message id → the frame's seq),
// waiting for the re-read that brings them; each is handled once
const heard = new Map<string, number>();
const handled = new Set<string>();
store.onFrame((f) => {
  const id = messageHeard(f);
  const seq = seqOf(f.id);
  if (id && seq !== null && !handled.has(id)) heard.set(id, seq);
});

/** A linked object's row in *scope* (Now's main column, or a mission's Now
 * tab), when it is on screen: a mission's own row first, else any row that
 * names the object. */
function rowOf(r: Ref, scope: string): Element | null {
  const main = document.querySelector(scope);
  const all = (q: string) => (main ? [...main.querySelectorAll(q)] : []);
  const rows = [...(r.kind === 'mission' ? all(`li[data-mission="${CSS.escape(r.id)}"]`) : []), ...all(`[data-ref="${CSS.escape(`${r.kind}:${r.id}`)}"]`)];
  return rows.find((e) => {
    if (e.closest('.conversation')) return false; // a message's own card is not a row
    const b = e.getBoundingClientRect();
    return b.width > 0 && b.bottom > 0 && b.top < innerHeight && b.right > 0 && b.left < innerWidth;
  }) ?? null;
}

const headline = (h: string) => (Object.hasOwn(HEADLINE, h) ? HEADLINE[h] : h);

const HEADLINE: Record<string, string> = {
  needs_you: 'needs you',
  drift_found: 'drift found',
  failed: 'failed',
  completed: 'completed',
  drift_cleared: 'drift cleared',
  progressed: 'progressed',
  new_messages: 'new messages',
};

/** R13-03: a conversation's messages are one row that counts them. */
const newMessages = (n: number) => `${n} new ${n === 1 ? 'message' : 'messages'}`;

export function NowView() {
  const missions = useRead<MissionList>(paths.listMissions());
  const att = useRead<AttentionT>(paths.attentionItems());
  const all = missions.data?.missions ?? [];
  const active = activeMissions(all);
  const next = upcoming(all);
  const timed = scheduled(useRead<AutomationList>(paths.listAutomations()).data?.automations ?? []);
  const needs = att.data?.count ?? 0;
  const mapFits = useWide(MAP_MIN_WIDTH);
  return (
    <div className="view now">
      <h1 tabIndex={-1}>Now</h1>
      <p className="state-sentence" data-state-sentence="" aria-live="off">
        {missions.data && att.data ? stateSentence(active.length, needs) : null}
      </p>
      <AutomationLine />
      <div className="now-grid">
        <div className="now-main">
          <Section title="Needs you">
            <AttentionView limit={3} heading={false} />
          </Section>
          <Section title="Happening now" actions={<Fresh snap={missions} />}>
            <Loadable snap={missions} what="the missions">
              {() =>
                active.length ? (
                  <ul className="rows">
                    {active.map((m) => (
                      <MissionRow key={m.id} m={m} />
                    ))}
                  </ul>
                ) : (
                  <Empty>Nothing is in progress. Tell Archeus what you want below.</Empty>
                )
              }
            </Loadable>
          </Section>
          <DigestSection />
          {next.length || timed.length ? (
            <Section title="Upcoming">
              <ul className="rows" data-now="upcoming">
                {next.map((m) => (
                  <MissionRow key={m.id} m={m} />
                ))}
                {timed.map((a) => (
                  <li key={a.id} className="row-item" data-ref={`automation:${a.id}`}>
                    <a className="title" href="#/control/automations">{a.name}</a> · next run {ago(a.next_run_at)}
                  </li>
                ))}
              </ul>
            </Section>
          ) : null}
          <Decisions />
        </div>
        <div className="now-side">
          {mapFits && active.length ? <MapSection missions={all} /> : null}
          <Conversation />
        </div>
      </div>
    </div>
  );
}

/** The background automation line (rulebook §9): quiet, and a link to them. */
function AutomationLine() {
  const a = useRead<AutomationList>(paths.listAutomations());
  const line = a.data ? automationLine(a.data.automations) : null;
  return line ? (
    <p className="automation-line" data-automation-line="">
      <a href="#/control/automations">{line}</a>
    </p>
  ) : null;
}

/** Recent decisions (rulebook §9, O-6): each row names its object and links it. */
function Decisions() {
  const ap = useRead<ApprovalList>(paths.listApprovals());
  const rd = useRead<RouteDecisionList>(paths.listRouteDecisions());
  const kn = useRead<KnowledgeList>(paths.listKnowledge({ type: 'DECISION', state: 'CONFIRMED' }));
  const changed = useChanged();
  const rows = ap.data && rd.data && kn.data ? recentDecisions(ap.data.approvals, rd.data.route_decisions, kn.data.knowledge) : [];
  return rows.length ? (
    <Section title="Recent decisions">
      <ul className="rows" data-now="decisions">
        {rows.map((d) => (
          <li key={d.kind + d.id} className="row-item" data-ref={`${d.kind}:${d.id}`} {...thread(changed(d.kind, d.id))}>
            <a href={objectHref(d.kind, d.id)}>
              <RefLabel kind={d.kind} id={d.id} />
            </a>
            {d.mission ? (
              <>
                {' '}
                for{' '}
                <a href={objectHref('mission', d.mission)}>
                  <RefLabel kind="mission" id={d.mission} />
                </a>
              </>
            ) : null}{' '}
            · {d.words} <span className="age">{ago(d.at)}</span>
            <Changed on={changed(d.kind, d.id)} />
          </li>
        ))}
      </ul>
    </Section>
  ) : null;
}

/** The live map's block: its seeds are the active missions, its live set the
 * attempts Core's status lists — the same derivation the strip counts. */
function MapSection({ missions }: { missions: MissionList['missions'] }) {
  const status = useRead<Status>(paths.status());
  const seeds = mapSeeds(missions);
  const ids = attemptIds(status.data?.live);
  const key = ids.join();
  const live = useMemo(() => new Set(ids), [key]);
  return (
    <Section title="Live map" actions={<Fresh snap={status} />}>
      <LiveMap seeds={seeds} live={live} />
    </Section>
  );
}

/** The offline snapshot (P19 B7): the last Now this client read, shown on a
 * cold start with no Core. Read-only by construction — plain text, no link, no
 * command, no read of its own. */
export function OfflineNow({ kept }: { kept: Kept[] }) {
  const [status, digest, att, missions] = NOW_READS.map((p) => kept.find((k) => k.path === p)!.data) as [Status, Digest, AttentionT, MissionList];
  const at = new Date(asOf(kept));
  const all = missions.missions;
  const active = activeMissions(all);
  const next = upcoming(all);
  // a row is named from the kept missions (R13-02): a mission by its title,
  // anything Attention ties to a mission by that mission's; else its kind alone
  const titles = new Map(all.map((m) => [m.id, m.title]));
  const titleOf = (ref: { kind: string; id: string }, mission?: string | null) =>
    titles.get(ref.kind === 'mission' ? ref.id : (mission ?? att.items.find((i) => i.ref.kind === ref.kind && i.ref.id === ref.id)?.mission_id ?? ''));
  return (
    <main className="main offline-now" data-offline-snapshot="">
      <div className="view now">
        <p className="banner" role="status">
          Offline — as of {at.toLocaleString()} ({ago(at.toISOString())}). This is what this client last read; nothing here can be changed until Archeus is reachable.
        </p>
        <h1>Now</h1>
        <p className="state-sentence">{stateSentence(active.length, att.count)}</p>
        <p className="hint">{headerLine(status)}</p>
        <Section title="Needs you">
          {att.items.length ? (
            <ul className="rows">
              {att.items.map((i) => {
                const title = titleOf(i.ref, i.mission_id);
                return (
                  <li key={i.kind + i.ref.id} className="row-item" data-ref={i.ref.kind + ':' + i.ref.id}>
                    <StateBadge machine={own(MACHINE, i.kind) ?? ''} state={i.state} />
                    {title ? <span className="title"> · {title}</span> : null}
                    {' '}{attentionLabel(i)}
                    {i.reason ? ` · ${i.reason}` : null}
                  </li>
                );
              })}
            </ul>
          ) : (
            <Empty>Nothing needed you.</Empty>
          )}
        </Section>
        <Section title="Happening now">
          {active.length ? (
            <ul className="rows">
              {active.map((m) => (
                <li key={m.id} className="row-item" data-mission={m.id}>
                  <StateBadge machine="mission" state={m.state} /> <span className="title">{m.title}</span>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>Nothing was in progress.</Empty>
          )}
        </Section>
        {digest.count ? (
          <Section title={`Since you last looked · ${digest.count} ${digest.count === 1 ? 'change' : 'changes'}`}>
            <ul className="digest">
              {digest.groups.map((x) => {
                const title = titleOf(x.ref);
                return (
                  <li key={x.ref.kind + x.ref.id} data-ref={`${x.ref.kind}:${x.ref.id}`}>
                    {x.headline === 'new_messages' ? newMessages(x.count) : (<>
                    <span className="ref">
                      <span className="ref-kind">{x.ref.kind.replace('_', ' ')}</span>
                      {title ? ` ${x.ref.kind === 'mission' ? '' : 'for '}${title}` : null}
                    </span>{' '}
                    · {headline(x.headline)} · {x.count} {x.count === 1 ? 'event' : 'events'}
                    </>)}
                  </li>
                );
              })}
            </ul>
          </Section>
        ) : null}
        {next.length ? (
          <Section title="Upcoming">
            <ul className="rows">
              {next.map((m) => (
                <li key={m.id} className="row-item" data-mission={m.id}>
                  <StateBadge machine="mission" state={m.state} /> <span className="title">{m.title}</span>
                </li>
              ))}
            </ul>
          </Section>
        ) : null}
      </div>
    </main>
  );
}

function DigestSection() {
  const d = useRead<Digest>(paths.digest());
  return (
    <Loadable snap={d} what="the digest">
      {(g) =>
        g.count === 0 ? null : (
          <Section
            title={`Since you last looked · ${g.count} ${g.count === 1 ? 'change' : 'changes'}`}
            actions={
              <ActionButton
                label="Dismiss"
                scope="control"
                run={() => api.ackDigest(send(), { up_to_seq: g.up_to_seq })}
                reread={[paths.digest()]}
              />
            }
          >
            {g.truncated ? <p className="hint">Some older events are no longer kept; this is what remains.</p> : null}
            <ul className="digest">
              {g.groups.map((x) => (
                <li key={x.ref.kind + x.ref.id} data-headline={x.headline} data-ref={`${x.ref.kind}:${x.ref.id}`} className="thread-rule">
                  {x.headline === 'new_messages' ? <a href="#/now">{newMessages(x.count)}</a> : (<>
                  <a href={objectHref(x.ref.kind, x.ref.id)}>
                    <RefLabel kind={x.ref.kind} id={x.ref.id} />
                  </a>{' '}
                  {headline(x.headline)} · {x.count} {x.count === 1 ? 'event' : 'events'}
                  </>)}
                </li>
              ))}
            </ul>
          </Section>
        )
      }
    </Loadable>
  );
}

/** A conversation (§5): the primary one on Now, a mission's own thread on its
 * Now tab (P19 S1; a mission's id names its thread). A surface, not the
 * application. A card shows the live row its ref names, never a copy. */
export function Conversation({ conversation = 'primary', scope = '.now-main', title = 'Conversation', label = 'Conversation with Archeus' }: { conversation?: string; scope?: string; title?: string; label?: string }) {
  const msgs = useRead<MessageList>(paths.listMessages(conversation));
  const [text, setText] = useState('');
  const [sent, setSent] = useState<string | null>(null);
  // P28 S10b: a READ command's answer, kept in this session only (the server writes nothing to the thread)
  const [answers, setAnswers] = useState<{ command: string; rows: [string, string][] }[]>([]);
  useEffect(() => setAnswers([]), [conversation]);
  // the slash menu (T-153 S10): rows for a typed "/", the active one, Escape's close, and the last pick
  const commands = useRead<CommandList>(paths.listCommands());
  const [menuClosed, setMenuClosed] = useState(false);
  const [at, setAt] = useState(-1);
  const [picked, setPicked] = useState<Picked | null>(null);
  const [say, setSay] = useState('');
  const prefix = slashPrefix(text);
  const rows = prefix !== null && !menuClosed ? slashRows(commands.data?.commands ?? [], prefix) : [];
  const sel = rows[at]?.available ? at : rows.findIndex((r) => r.available);
  const menuId = `${composerId(conversation)}-menu`;
  const pick = (i: number) => {
    const fill = pickRow(rows[i]);
    if (!fill) return;
    setText(fill);
    setPicked({ name: rows[i].name, text: fill });
    setAt(-1);
  };
  const list = msgs.data?.messages ?? [];
  const shown = list.slice(-100);
  const [line, setLine] = useState<{ key: string; to: Ref } | null>(null);
  const endLine = useCallback(() => setLine(null), []);
  // T1: a message heard arriving, now read, is said in words and, when a row
  // of what it touched is on screen, draws its line — once, one at a time
  useEffect(() => {
    for (const m of list) {
      const seq = heard.get(m.id);
      if (seq === undefined) continue;
      heard.delete(m.id);
      handled.add(m.id);
      const links = m.author === 'archeus' ? linksOf(m.links) : [];
      if (!links.length) continue;
      void Promise.all(links.map((l) => refName(l.kind, l.id))).then((names) => announce(threadWords(names)));
      const target = targetOf(links, (r) => rowOf(r, scope) !== null);
      if (!target || !timeline.start('thread-travel', 'message:' + m.id, seq, performance.now(), reducedMotion())) continue;
      setLine({ key: m.id, to: target });
    }
  }, [list, scope]);
  return (
    <section className="conversation" aria-label={label}>
      <h2>{title}</h2>
      <Loadable snap={msgs} what="the conversation">
        {() =>
          shown.length ? (
            <ol className="messages">
              {list.length > shown.length ? <li className="hint">{list.length - shown.length} older messages are not shown.</li> : null}
              {shown.map((m) => (
                <MessageRow key={m.id} m={m} conversation={conversation} />
              ))}
            </ol>
          ) : (
            <Empty>No messages yet. Tell Archeus what you want.</Empty>
          )
        }
      </Loadable>
      {line ? <ThreadLine key={line.key} from={line.key} to={line.to} scope={scope} onEnd={endLine} /> : null}
      {sent ? <p className="hint" role="status">Sent — Archeus is reading it.</p> : null}
      {answers.length ? (
        <>
          <p className="hint">Read answers are not saved to the conversation; they stay on this screen for this session.</p>
          <ol className="messages">
            {answers.map((a, i) => (
              <li key={i} className="msg archeus" data-read={a.command}>
                <span className="who">Archeus</span>
                <p className="text">/{a.command}</p>
                <dl className="read-answer">
                  {a.rows.map(([k, v], j) => (
                    <div key={j}>
                      <dt>{k}</dt>
                      <dd>{v}</dd>
                    </div>
                  ))}
                </dl>
              </li>
            ))}
          </ol>
        </>
      ) : null}
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
        }}
      >
        <label htmlFor={composerId(conversation)} className="sr">
          Tell Archeus what you want
        </label>
        {rows.length ? (
          <ul className="slash-menu" role="listbox" id={menuId} aria-label="Commands">
            {rows.map((c, i) => (
              <li
                key={c.name}
                id={`${menuId}-${i}`}
                role="option"
                aria-selected={i === sel}
                aria-disabled={c.available ? undefined : true}
                className={i === sel ? 'slash-row on' : 'slash-row'}
                onMouseDown={(e) => e.preventDefault()} // a tap picks; focus stays in the composer
                onClick={() => pick(i)}
              >
                <span className="slash-name">/{c.name}</span>
                {c.aliases.length ? <span className="slash-alias">{c.aliases.map((a) => `/${a}`).join(' ')}</span> : null}
                <span className="slash-class">{c.class}</span>
                <span className="slash-desc">{c.description.en}</span>
                {c.available ? null : <span className="slash-reason">{c.reason}</span>}
              </li>
            ))}
          </ul>
        ) : null}
        <p className="sr" role="status" aria-live="polite">{say}</p>
        <textarea
          id={composerId(conversation)}
          rows={2}
          value={text}
          placeholder="Tell Archeus what you want…"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={rows.length > 0}
          aria-controls={rows.length ? menuId : undefined}
          aria-activedescendant={sel >= 0 ? `${menuId}-${sel}` : undefined}
          onChange={(e) => {
            setText(e.target.value);
            setMenuClosed(false);
            setAt(-1);
          }}
          onKeyDown={(e) => {
            if (!rows.length) return;
            const what = pressed('composer', e.key);
            if (what === 'next' || what === 'previous') {
              e.preventDefault();
              const to = stepActive(rows, sel, what === 'next' ? 1 : -1);
              setAt(to);
              if (rows[to]) setSay(`${rows[to].name}: ${rows[to].description.en}, ${rows[to].class}`);
            } else if (what === 'pick' && sel >= 0) {
              e.preventDefault();
              pick(sel);
            } else if (what === 'dismiss') {
              e.preventDefault();
              setMenuClosed(true);
            }
          }}
        />
        <ActionButton
          label="Send"
          scope="control"
          kind="primary"
          disabled={text.trim() ? null : 'Write a message first.'}
          run={(key) => api.postMessage(send(), conversation, { text, idempotency_key: key, ...commandBody(picked, text, key) })}
          sig={sendSig(picked, text)}
          reread={[paths.listMessages(conversation)]}
          onDone={(out) => {
            const read = readAnswerOf(out);
            if (read) setAnswers((cur) => keepAnswers(cur, { command: read.command, rows: readRows(read.result) }));
            else setSent(text);
            setPicked(null);
            setText((cur) => (cur === text ? '' : cur));
          }}
        />
      </form>
    </section>
  );
}

/** The composer's id: the primary one keeps the id it always had. */
const composerId = (c: string) => (c === 'primary' ? 'composer' : `composer-${c}`);

/** The line itself, measured in the layout pass just before it is painted, so
 * it starts where the message and the row are when it first shows. */
function ThreadLine({ from, to, scope, onEnd }: { from: string; to: Ref; scope: string; onEnd: () => void }) {
  const el = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    // placed again whenever the page moves under it (a re-read adding a row
    // above the target): its place is set, never animated
    const place = () => {
      const a = document.querySelector(`[data-message="${CSS.escape(from)}"]`);
      const b = rowOf(to, scope);
      if (!a || !b || !el.current) return false;
      const l = lineBetween(a.getBoundingClientRect(), b.getBoundingClientRect());
      Object.assign(el.current.style, { left: `${l.x}px`, top: `${l.y}px`, width: `${l.length}px` });
      el.current.style.setProperty('--angle', `${l.angle}rad`);
      return true;
    };
    if (!place()) return onEnd();
    const ro = new ResizeObserver(() => void place());
    const mo = new MutationObserver(() => void place());
    document.querySelectorAll(`${scope}, .conversation`).forEach((e) => {
      ro.observe(e);
      mo.observe(e, { childList: true, subtree: true });
    });
    return () => {
      ro.disconnect();
      mo.disconnect();
    };
  }, [from, to, onEnd]);
  // in the body: a size container (the inspector) is the containing block of a
  // fixed descendant, which would place the line by the panel, not the viewport
  return createPortal(<span ref={el} className="thread-line" data-thread-line={from} aria-hidden="true" onAnimationEnd={onEnd} />, document.body);
}

function MessageRow({ m, conversation }: { m: Message; conversation: string }) {
  const archeus = m.author === 'archeus';
  const changed = useChanged();
  // a link no card already shows is shown as one: the thread's object, by name
  const bare = linksOf(m.links).filter((l) => !m.cards.some((c) => c.ref.kind === l.kind && c.ref.id === l.id));
  return (
    <li className={`msg ${m.author}`} data-message={m.id} aria-roledescription={archeus ? 'AI-generated message' : undefined}>
      <span className="who">{archeus ? 'Archeus' : m.author === 'user' ? 'You' : 'System'}</span>
      <p className="text">{m.text}</p>
      {m.cards.length || bare.length ? (
        <div className="cards">
          {m.cards.map((c, i) => (
            <CardRef key={i} type={c.type} kind={c.ref.kind} id={c.ref.id} intent={m.intent_id ?? undefined} changed={changed(c.ref.kind, c.ref.id)} conversation={conversation} message={m.id} card={c} />
          ))}
          {bare.map((l) => (
            <a key={l.kind + l.id} className="card" href={objectHref(l.kind, l.id)} data-ref={`${l.kind}:${l.id}`} {...thread(changed(l.kind, l.id))}>
              <RefLabel kind={l.kind} id={l.id} />
              <Changed on={changed(l.kind, l.id)} />
            </a>
          ))}
        </div>
      ) : null}
      <span className="age">{ago(String(m.created_at ?? ''))}</span>
    </li>
  );
}

/** A card is a link to the live object, labelled by its type. Challenge and
 * clarification cards answer through P7's command. */
function CardRef({ type, kind, id, intent, changed, conversation, message, card }: { type: string; kind: string; id: string; intent?: string; changed: boolean; conversation: string; message: string; card: object }) {
  const [answer, setAnswer] = useState('');
  if ((type === 'challenge' || type === 'clarification') && kind === 'intent') {
    return (
      <article className="card" aria-label={type}>
        <p>{type === 'challenge' ? 'Archeus disagrees with what is recorded. Keep going, or drop it?' : 'Archeus needs an answer before it can start.'}</p>
        {type === 'challenge' ? (
          <div className="row">
            <ActionButton label="Proceed anyway" scope="control" run={(key) => api.clarifyIntent(send(), id, { choice: 'proceed', idempotency_key: key })} reread={[paths.listMessages(conversation)]} />
            <ActionButton label="Drop it" scope="control" run={(key) => api.clarifyIntent(send(), id, { choice: 'drop', idempotency_key: key })} reread={[paths.listMessages(conversation)]} />
          </div>
        ) : (
          <div className="row">
            <label>
              Your answer
              <input value={answer} onChange={(e) => setAnswer(e.target.value)} />
            </label>
            <ActionButton label="Answer" scope="control" disabled={answer.trim() ? null : 'Write an answer first.'} run={(key) => api.clarifyIntent(send(), id, { text: answer, idempotency_key: key })} sig={answer} reread={[paths.listMessages(conversation)]} />
          </div>
        )}
        {intent ? null : null}
      </article>
    );
  }
  if (type === 'approval' && kind === 'approval') return <ChatApproval id={id} conversation={conversation} />;
  if (type === 'estop') return <ChatEstop />;
  if (type === 'stop' && kind === 'mission') return <ChatStop id={id} conversation={conversation} message={message} />;
  if ((type === 'cancel' || type === 'resume') && kind === 'mission') return <ChatAsk type={type} id={id} conversation={conversation} message={message} says={(card as { says?: string }).says ?? ''} />;
  if (type === 'pause' && kind === 'mission') return <ChatAsk type={type} id={id} conversation={conversation} message={message} says={(card as { says?: string }).says ?? ''} />;
  if (type === 'route_explanation' && kind === 'route_decision') return <ChatRouteExplanation id={id} />;
  if (type === 'change') return <ChatChange card={card as ChangeCard} conversation={conversation} />;
  if (type === 'knowledge' && kind === 'knowledge_item' && typeof (card as { scope?: unknown }).scope === 'string') return <ChatRemember id={id} card={card as RememberCard} conversation={conversation} />;
  return (
    <a className="card" href={objectHref(kind, id)} data-ref={`${kind}:${id}`} {...thread(changed)}>
      <span className="card-type">{type.replace('_', ' ')}</span> {kind === 'mission' ? <LiveMission id={id} /> : <RefLabel kind={kind} id={id} />}
      <Changed on={changed} />
    </a>
  );
}

/** An approval asked for, in the conversation (P19 S3): Approve or Reject
 * here sends the turn with this card's hash and version, and Core decides it
 * exactly as Attention's buttons do (G1). A step-up is given in Attention. */
function ChatApproval({ id, conversation }: { id: string; conversation: string }) {
  const s = useRead<Approval>(paths.getApproval(id));
  const me = useRead<Sync>(paths.sync());
  const a = s.data;
  if (!a) return <RefLabel kind="approval" id={id} />;
  // a local client's step-up is being local; a PIN is asked for in Attention
  const capability = me.data?.client.capabilities.step_up;
  // an unread or unknown capability blocks the press, with the same words as Attention (stepUpBlocked)
  const stepUp = !a.step_up ? null : capability === 'pin' ? 'It needs this client’s PIN, which Attention asks for.' : stepUpBlocked(capability, '');
  const scope = typeof a.presented.scope === 'string' ? a.presented.scope : a.kind;
  const decided = a.state !== 'PENDING' ? `This approval is ${a.state.toLowerCase()}.` : null;
  // approve and refuse have their own gates: an expired approval is closed to approve but still refusable (fyq557, fyq565)
  const approveClosed = decided ?? (!a.eligible ? `Approving is not possible now: ${a.eligible_why ?? 'no reason given'}.` : stepUp);
  const refuseClosed = decided ?? (a.refuse_eligible ?? a.eligible ? null : `Not decidable now: ${a.eligible_why ?? 'no reason given'}.`);
  const pinLink = a.state === 'PENDING' && capability === 'pin' && a.step_up ? <a href="#/attention">Open Attention</a> : null;
  const decision = { approval_id: a.id, action_hash: a.action_hash, expected_version: a.version };
  const reread = [paths.listMessages(conversation), paths.getApproval(id), paths.attentionItems(), paths.listMissions()];
  return (
    <article className="card" aria-label="approval" data-approval={a.id} data-state={a.state}>
      <p>Approve {scope}?</p>
      {a.kind === 'action' ? ((a.presented.what as Asked[] | undefined) ?? []).map((w, i) => (
        <div key={i} className="mono">
          {w.class} {w.target}
          <Exactly of={w} />
        </div>
      )) : null}
      {decided || (approveClosed && refuseClosed) ? (
        <p className="hint">
          {decided ?? approveClosed} {pinLink}
        </p>
      ) : (
        <div className="row">
          {approveClosed ? (
            <p className="hint">
              {approveClosed} {pinLink}
            </p>
          ) : (
            <ActionButton label="Approve" scope="approve" kind="primary" run={(key) => api.postMessage(send(), conversation, { text: 'approve', decision, idempotency_key: key })} reread={reread} />
          )}
          {refuseClosed ? (
            <p className="hint">{refuseClosed}</p>
          ) : (
            <ActionButton label="Reject" scope="approve" confirm="Reject what this approval asks. A decided approval cannot be changed." run={(key) => api.postMessage(send(), conversation, { text: 'reject', decision, idempotency_key: key })} reread={reread} />
          )}
        </div>
      )}
    </article>
  );
}

/** `emergency stop` said in the conversation (P19 B10): the card is its
 * confirmation and runs the strip's own command (G2). */
function ChatEstop() {
  const st = useRead<Status>(paths.status());
  return (
    <article className="card" aria-label="emergency stop">
      <p>Every running execution is killed now and Archeus refuses new work until you re-arm it. Missions are not lost; they wait.</p>
      {st.data?.armed === true ? (
        <div className="row">
          <ActionButton label="Emergency stop" scope="control" kind="danger" run={(key) => api.estop(send(), { idempotency_key: key })} reread={['/v1']} />
        </div>
      ) : (
        <p className="hint">{st.data?.armed === false ? 'The emergency stop is engaged.' : 'Checking whether Archeus is armed…'}</p>
      )}
    </article>
  );
}

/** `stop` on a running mission (P19 B10, C-33; Q332): one card that, confirmed,
 * pauses it; Core does it in the confirming turn, and the work is kept. */
function ChatStop({ id, conversation, message }: { id: string; conversation: string; message: string }) {
  const m = useRead<{ state: string; title: string }>(paths.getMission(id));
  const open = m.data && (m.data.state === 'EXECUTING' || m.data.state === 'PAUSED');
  return (
    <article className="card" aria-label="stop mission" data-ref={`mission:${id}`}>
      <p>
        Stop {m.data ? `“${m.data.title}”` : 'this mission'}: it is paused and its work is kept. Saying resume continues it.
      </p>
      {m.data && !open ? (
        <p className="hint">
          This mission is {m.data.state.toLowerCase()}. <StateBadge machine="mission" state={m.data.state} />
        </p>
      ) : (
        <div className="row">
          <ActionButton label="Stop mission" scope="control" kind="danger" run={(key) => api.postMessage(send(), conversation, { text: 'stop', confirm: { message_id: message }, idempotency_key: key })} reread={[paths.listMessages(conversation), paths.getMission(id), paths.listMissions()]} />
        </div>
      )}
    </article>
  );
}

/** A `cancel`, `pause` or `resume` ask (T-151 G6, A-PAUSE-1206): Core said what it would do and changed nothing.
 * Its own word confirms it, through the same chat confirm the `stop` card uses. */
/** The mission whose cancel card a button just asked for: the card scrolls itself into
 * view once, so the person lands on it. */
let landOn: string | null = null;
export const landOnCancelCard = (mission: string) => {
  landOn = mission;
};
const land = (id: string) => (el: HTMLElement | null) => {
  if (!el || landOn !== id) return;
  landOn = null;
  el.scrollIntoView({ block: 'center' });
};

function ChatAsk({ type, id, conversation, message, says }: { type: 'cancel' | 'pause' | 'resume'; id: string; conversation: string; message: string; says: string }) {
  const [pin, setPin] = useState('');
  const capability = useRead<Sync>(paths.sync()).data?.client.capabilities.step_up;
  // a paired PIN client cancels with its PIN (fyq1601, Q139); a local client needs none
  const needsPin = type === 'cancel' && capability === 'pin';
  const cancelClosed = type === 'cancel' ? stepUpBlocked(capability, pin) : null;
  return (
    <article className="card" aria-label={`${type} mission`} data-ref={`mission:${id}`} ref={type === 'cancel' ? land(id) : undefined}>
      <p>{says}</p>
      <div className="row">
        {needsPin ? (
          <label className="pin">
            This client’s PIN (cancelling from a paired client needs it)
            <input type="password" inputMode="numeric" autoComplete="off" pattern="[0-9]*" value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))} maxLength={12} />
          </label>
        ) : null}
        {type === 'cancel'
          ? <ActionButton label="Cancel mission" scope="control" kind="danger" disabled={cancelClosed} sig={needsPin ? pin : undefined} run={(key) => api.postMessage(send(), conversation, { text: 'cancel', confirm: { message_id: message }, step_up: needsPin ? pin : undefined, idempotency_key: key })} reread={[paths.listMessages(conversation), paths.getMission(id), paths.listMissions()]} />
          : type === 'pause'
            ? <ActionButton label="Pause mission" scope="control" kind="secondary" run={(key) => api.postMessage(send(), conversation, { text: 'pause', confirm: { message_id: message }, idempotency_key: key })} reread={[paths.listMessages(conversation), paths.getMission(id), paths.listMissions()]} />
            : <ActionButton label="Resume mission" scope="control" kind="secondary" run={(key) => api.postMessage(send(), conversation, { text: 'resume', confirm: { message_id: message }, idempotency_key: key })} reread={[paths.listMessages(conversation), paths.getMission(id), paths.listMissions()]} />}
      </div>
    </article>
  );
}

/** `why`'s card (P19 B10, G5): the RouteDecision itself, read from Core. */
function ChatRouteExplanation({ id }: { id: string }) {
  const rd = useRead<RouteDecision>(paths.getRouteDecision(id));
  return (
    <a className="card" href={objectHref('route_decision', id)} data-ref={`route_decision:${id}`} aria-label="route explanation">
      <span className="card-type">route explanation</span> {rd.data ? rd.data.explanation : <RefLabel kind="route_decision" id={id} />}
    </a>
  );
}

type ChangeCard = {
  ref: { kind: string; id: string };
  scope: 'mission' | 'standing';
  says: string;
  command: { name: 'setMissionResources' | 'setResourcePolicy'; id: string; body: Record<string, unknown> };
  based_on: string | null;
};

const MISSION_FIELDS = ['preferred_accounts', 'preferred_harnesses', 'forbidden_accounts', 'forbidden_harnesses', 'max_cost_band', 'max_parallel', 'session_policy', 'from_session'];
const POLICY_FIELDS = ['consumption'];
/** Only the fields Core names: a card's body is data, never spread into a write. */
const pickFields = (body: Record<string, unknown>, keys: string[]) => Object.fromEntries(keys.filter((k) => k in body).map((k) => [k, body[k]]));

type RememberCard = { says: string; scope: string };

/** A remembered preference, or a lesson from /feedback, is a candidate until its card is confirmed (T-151 G4).
 * Confirm is one call to POST /v1/knowledge/{id}/confirm; the item keeps the scope the card named. */
function ChatRemember({ id, card, conversation }: { id: string; card: RememberCard; conversation: string }) {
  const k = useRead<KnowledgeDetail>(paths.getKnowledge(id));
  const candidate = k.data?.state === 'CANDIDATE';
  return (
    <article className="card" aria-label="remember" data-scope={card.scope}>
      <p>{card.says}</p>
      {candidate ? (
        <div className="row">
          <ActionButton label="Confirm" scope="control" run={(key) => api.confirmKnowledge(send(), id, { idempotency_key: key })} reread={[paths.listMessages(conversation), paths.getKnowledge(id), paths.listKnowledge()]} />
        </div>
      ) : k.data ? (
        <p className="hint">This {k.data.type === 'LESSON' ? 'lesson' : 'preference'} is {String(k.data.state ?? 'unknown').toLowerCase()}.</p>
      ) : k.error ? (
        <p className="hint">What this card proposes could not be loaded.</p>
      ) : null}
    </article>
  );
}

/** A widening or standing directive (P19 B10, ADR-0042 §3): Core proposed it;
 * confirming runs the existing `admin` route with Core's own body. A mission's
 * proposal is closed once its resources were set again since. */
function ChatChange({ card, conversation }: { card: ChangeCard; conversation: string }) {
  const m = useRead<Mission>(card.scope === 'mission' ? paths.getMission(card.ref.id) : null);
  const accounts = useRead<AccountList>(card.command.name === 'setResourcePolicy' ? paths.listAccounts() : null);
  const policy = accounts.data?.accounts.find((a) => a.id === card.command.id)?.resource_policy;
  const since = ((m.data?.resource_preferences ?? {}) as { since?: string }).since ?? null;
  const stale = card.scope === 'mission' && m.data && since !== card.based_on;
  const unread = card.scope === 'mission' && !m.data;
  const otherMission = card.scope === 'mission' && card.command.id !== card.ref.id;
  const body = card.command.body;
  return (
    <article className="card" aria-label="change" data-scope={card.scope}>
      <p>{card.says}</p>
      {otherMission ? (
        <p className="hint">This change names another mission than the one it was proposed for, so it cannot be saved here.</p>
      ) : unread ? (
        <p className="hint">This mission cannot be read now, so its resources cannot be checked against this change.</p>
      ) : stale ? (
        <p className="hint">This mission’s resources were set again since; say it again to get a new proposal.</p>
      ) : card.command.name === 'setMissionResources' ? (
        <div className="row">
          <ActionButton label="Save preferences" scope="admin" disabled={typeof m.data?.version === 'number' ? null : 'This mission cannot be read now, so its version cannot be checked.'} stepUp run={(key, pin) => api.setMissionResources(send(), card.command.id, { ...pickFields(body, MISSION_FIELDS), expected_version: m.data?.version, idempotency_key: key, step_up: pin })} reread={[paths.listMessages(conversation), paths.getMission(card.command.id)]} />
        </div>
      ) : card.command.name === 'setResourcePolicy' ? (
        <div className="row">
          <ActionButton label="Save policy" scope="admin" disabled={policy ? null : 'This policy cannot be read now, so its version cannot be checked.'} stepUp run={(key, pin) => api.setResourcePolicy(send(), card.command.id, { ...pickFields(body, POLICY_FIELDS), expected_version: policy?.version, idempotency_key: key, step_up: pin })} reread={[paths.listMessages(conversation), paths.listAccounts()]} />
        </div>
      ) : (
        <p className="hint">This change cannot be saved here: its command is unknown.</p>
      )}
    </article>
  );
}

function LiveMission({ id }: { id: string }) {
  const m = useRead<{ state: string; title: string }>(paths.getMission(id));
  return m.data ? (
    <span>
      {' '}
      · {m.data.title} <StateBadge machine="mission" state={m.data.state} />
    </span>
  ) : null;
}
