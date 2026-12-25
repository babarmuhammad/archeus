// Attention (p16-design-gate §6.3): everything that waits on the user, from
// GET /v1/attention. Each item is decided through its own P9/P6/P13 command;
// nothing here judges eligibility — the row says whether it can be decided.
import { useEffect, useState } from 'react';
import { paths, api, type Approval, type Attention as AttentionT, type AttentionItem, type Sync, type Verification } from '../api/generated.ts';
import { announceApproval } from '../a11y/announce.ts';
import { decideBody, tupleKey } from '../data/commands.ts';
import { send } from '../data/core.ts';
import { useRead, useRefresh } from '../data/cache.ts';
import { href, objectHref } from '../nav/destinations.ts';
import { own } from '../state/own.ts';
import { ago, attentionLabel, humanAsk, resetText, stepUpBlocked, type Asked } from '../state/present.ts';
import { ActionButton, Changed, Details, Empty, Exactly, Fresh, KV, Loadable, Prose, StateBadge, thread, useChanged, useMe } from '../components/ui.tsx';

export function AttentionView({ limit, heading = true }: { limit?: number; heading?: boolean }) {
  const snap = useRead<AttentionT>(paths.attentionItems());
  const changed = useChanged();
  const body = (
    <Loadable snap={snap} what="Attention">
      {(a) => {
        const items = limit ? a.items.slice(0, limit) : a.items;
        if (!a.items.length) return <Empty>Nothing waits on you.</Empty>;
        return (
          <>
            <ul className="attention">
              {items.map((i) => (
                <li key={tupleKey(i.kind, i.ref.id)} data-ref={i.ref.kind + ':' + i.ref.id} {...thread(changed(i.ref.kind, i.ref.id))}>
                  <AttentionEntry item={i} />
                  <Changed on={changed(i.ref.kind, i.ref.id)} />
                </li>
              ))}
            </ul>
            {limit && a.items.length > limit ? (
              <a href="#/attention">All {a.items.length} items that wait on you</a>
            ) : null}
          </>
        );
      }}
    </Loadable>
  );
  if (!heading) return body;
  return (
    <div className="view">
      <h1 tabIndex={-1}>Attention</h1>
      <Fresh snap={snap} />
      {body}
    </div>
  );
}

function AttentionEntry({ item }: { item: AttentionItem }) {
  const title = attentionLabel(item);
  return (
    <article className="att" aria-label={title} data-kind={item.kind}>
      <header>
        <StateBadge machine={own(MACHINE, item.kind) ?? ''} state={item.state} />
        <span className="att-kind">{title}</span>
        <span className="age">{ago(item.since)}</span>
      </header>
      {item.kind === 'approval' ? (
        <ApprovalCard id={item.ref.id} />
      ) : item.kind === 'verification' ? (
        <VerificationDecision item={item} />
      ) : item.kind === 'knowledge' ? (
        <KnowledgeProposal item={item} />
      ) : (
        <p>
          {item.reason ? <span><Prose text={item.reason} /> · </span> : null}
          {typeof item.until === 'string' ? <span>{resetText(item.until)} · </span> : null}
          <a href={Object.hasOwn(LINK, item.kind) ? LINK[item.kind]?.(item) ?? '#/attention' : '#/attention'}>Open</a>
        </p>
      )}
    </article>
  );
}

export const MACHINE: Record<string, string> = {
  approval: 'approval',
  verification: 'verification',
  mission: 'mission',
  knowledge: 'knowledge_item',
  drift: 'architecture',
  automation: 'automation',
  account: 'account_health',
};

export const LINK: Record<string, (i: AttentionItem) => string> = {
  mission: (i) => objectHref('mission', i.ref.id),
  drift: (i) => (i.project_id ? href({ view: 'world', project: i.project_id }) : '#/world'),
  automation: () => '#/control/automations',
  account: () => '#/control/resources',
};

/** The approval card (ui-architecture §4.10): the canonical action as Core
 * rendered it, why it asks, what each answer does, when it expires. */
export function ApprovalCard({ id }: { id: string }) {
  const snap = useRead<Approval>(paths.getApproval(id));
  const sync = useRead<Sync>(paths.sync());
  useRefresh(paths.getApproval(id), 30000); // eligibility moves with the clock (expiry)
  const { can } = useMe();
  const [pin, setPin] = useState('');
  // ActionButton shows no error of its own once it has a report: a refusal, a wrong PIN or a network failure shows here
  const [approveSaid, setApproveSaid] = useState<string | null>(null);
  useEffect(() => {
    if (snap.data?.state === 'PENDING') announceApproval(id, `An approval waits for you: ${String((snap.data.presented as { scope?: string })?.scope ?? snap.data.kind)}.`);
  }, [id, snap.data?.state]);
  return (
    <Loadable snap={snap} what="the approval">
      {(a) => {
        const p = a.presented as {
          what?: Asked[];
          why?: string;
          scope?: string;
          against?: { mission?: { title: string }; plan?: { version: number; digest?: string; summary?: string; summary_by?: string } };
          consequences?: { approve?: string; reject?: string; request_changes?: string | null };
          reusable?: string;
        };
        const stepUp = !!a.step_up;
        const capability = sync.data?.client.capabilities.step_up;
        const needsPin = stepUp && capability === 'pin';
        const destructive = stepUp || (p.what ?? []).some((w) => ['destructive', 'deploy'].includes(w.class ?? ''));
        const notEligible = a.state !== 'PENDING' ? `This approval is ${a.state.toLowerCase()}.` : !a.eligible ? `Not decidable now: ${a.eligible_why ?? 'no reason given'}.` : null;
        const notRefusable = a.state !== 'PENDING' ? `This approval is ${a.state.toLowerCase()}.` : !(a.refuse_eligible ?? a.eligible) ? 'Not decidable now.' : null;
        const decided = a.decided_by ? `Decided ${ago(String(a.decided_at))}${a.decided_by === sync.data?.client.principal_id ? ' on this client' : ' on another client'}` : null;
        const extra = () => ({ step_up: needsPin ? pin : undefined });
        const reread = [paths.listApprovals(), paths.attentionItems(), paths.listMissions()];
        const approve = (
          <ActionButton
            key="a"
            label={a.kind === 'plan' ? 'Approve plan' : 'Approve'}
            scope="approve"
            kind="primary"
            disabled={notEligible ?? (stepUp ? stepUpBlocked(capability, pin) : null)}
            run={(key) => api.decideApproval(send(), a.id, decideBody(a, 'approve', key, extra()))}
            sig={needsPin ? pin : undefined}
            reread={reread}
            report={(o) => {
              setPin('');
              setApproveSaid(o.ok ? null : o.why);
            }}
          />
        );
        const reject = (
          <ActionButton
            key="r"
            label="Reject"
            scope="approve"
            kind={destructive ? 'danger' : 'secondary'}
            disabled={notRefusable}
            confirm={`Reject what this approval asks${p.consequences?.reject ? `: ${p.consequences.reject}` : ''}. A decided approval cannot be changed.`}
            run={(key) => api.decideApproval(send(), a.id, decideBody(a, 'reject', key))}
            reread={reread}
          />
        );
        return (
          <div className="approval" data-state={a.state}>
            <p className="ask">
              {p.scope ? <strong>Approve {p.scope}</strong> : null}
              {p.against?.mission ? <> for <a href={objectHref('mission', a.mission_id)}>{p.against.mission.title}</a></> : null}
              {p.against?.plan ? <> · plan v{p.against.plan.version}</> : null}
            </p>
            <table className="canonical">
              <caption className="sr">What exactly will happen</caption>
              <thead>
                <tr>
                  <th scope="col">Task</th>
                  <th scope="col">Class</th>
                  <th scope="col">Target</th>
                  <th scope="col">Policy</th>
                </tr>
              </thead>
              <tbody>
                {(p.what ?? []).map((w, i) => (
                  <tr key={i}>
                    <td className="mono" data-label="Task">
                      {w.task}
                      {w.title ? ` · ${w.title}` : ''}
                    </td>
                    <td className="mono" data-label="Class">{w.class}</td>
                    <td className="mono" data-label="Target">{w.target ?? ((w.paths ?? []).join(', ') || '—')}<Exactly of={w} /></td>
                    <td data-label="Policy">
                      {w.decision}
                      {w.why ? <> — <Prose text={w.why} /></> : ''}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <KV
              rows={[
                ['Why it asks', p.why ? <Prose text={p.why} /> : '—'],
                ['If you approve', p.consequences?.approve ? <Prose text={p.consequences.approve} /> : '—'],
                ['If you reject', p.consequences?.reject ? <Prose text={p.consequences.reject} /> : '—'],
                ['Expires', `${a.expires_at} (${ago(a.expires_at)})`],
                ['Covers', p.reusable ?? '—'],
              ]}
            />
            <Details rows={[['Action hash (what an approval is bound to)', a.action_hash], ['Approval id', a.id], ['Mission id', a.mission_id], ['Plan id', a.plan_id]]} />
            {p.against?.plan?.summary ? (
              <p className="provenance">
                Plan summary, {p.against.plan.summary_by ?? 'model-written'}: {p.against.plan.summary}
              </p>
            ) : null}
            {needsPin && a.state === 'PENDING' ? (
              <label className="pin">
                This client’s PIN (step-up)
                <input type="password" inputMode="numeric" autoComplete="off" pattern="[0-9]*" value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))} maxLength={12} />
              </label>
            ) : null}
            {decided ? <p className="decided">{decided}</p> : null}
            <div className="row decide">{destructive ? [reject, approve] : [approve, reject]}</div>
            {approveSaid ? <p className="err" role="alert">{approveSaid}</p> : null}
            {a.kind === 'plan' && a.state === 'PENDING' && can('approve') ? (
              <RequestChanges approval={a} />
            ) : null}
          </div>
        );
      }}
    </Loadable>
  );
}

function RequestChanges({ approval }: { approval: Approval }) {
  const [note, setNote] = useState('');
  return (
    <div className="request-changes">
      <label>
        What should change? (the planner reads this)
        <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} />
      </label>
      <ActionButton
        label="Request changes"
        scope="approve"
        disabled={note.trim() ? ((approval.refuse_eligible ?? approval.eligible) ? null : 'Not decidable now.') : 'Say what should change.'}
        run={(key) => api.decideApproval(send(), approval.id, decideBody(approval, 'request_changes', key, { note }))}
        sig={note}
        reread={[paths.listApprovals(), paths.attentionItems(), paths.listMissions()]}
      />
    </div>
  );
}

function VerificationDecision({ item }: { item: AttentionItem }) {
  const [note, setNote] = useState('');
  const fresh = useRead<Verification>(paths.getVerification(item.ref.id));
  const human = item.state === 'AWAITING_HUMAN';
  const ask = humanAsk(item.reason, fresh.data?.criteria);
  const undecidable = fresh.data?.state === 'AWAITING_HUMAN' ? null : 'Not decidable now: its state was not read as waiting for you.';
  return (
    <div>
      <p className="att-why">
        {human ? ask.why : <>The verifier broke (<Prose text={item.reason ?? 'no reason'} />) — this is not a failure of the work.</>}{' '}
        <a href={objectHref('verification', item.ref.id)}>Evidence</a>
        {item.mission_id ? <> · <a href={objectHref('mission', item.mission_id, 'evidence')}>Mission</a></> : null}
      </p>
      {human && ask.open.length ? (
        <>
          <p>{ask.lead}</p>
          <ul className="att-why">
            {ask.open.map((text, n) => <li key={n}>{text}</li>)}
          </ul>
        </>
      ) : null}
      {human ? (
        <>
          <label>
            Note (optional)
            <input value={note} onChange={(e) => setNote(e.target.value)} />
          </label>
          <div className="row">
            <ActionButton label="Mark passed" scope="approve" kind="primary" disabled={undecidable} confirm="Mark this verification passed? This records your decision." run={(key) => api.decideVerification(send(), item.ref.id, { decision: 'accept', note, idempotency_key: key })} sig={note} reread={[paths.attentionItems(), paths.getVerification(item.ref.id), paths.listMissions()]} />
            <ActionButton label="Mark failed" scope="approve" disabled={undecidable} confirm="Mark this verification failed? This records your decision." run={(key) => api.decideVerification(send(), item.ref.id, { decision: 'reject', note, idempotency_key: key })} sig={note} reread={[paths.attentionItems(), paths.getVerification(item.ref.id), paths.listMissions()]} />
          </div>
        </>
      ) : null}
    </div>
  );
}

function KnowledgeProposal({ item }: { item: AttentionItem }) {
  return (
    <div>
      <p>
        Remember: <strong><Prose text={item.reason} /></strong> ({item.reason_code.toLowerCase()}) ·{' '}
        <a href={objectHref('knowledge_item', item.ref.id)}>Provenance</a> · <a href="#/world/review">Review all that wait</a>
      </p>
      <div className="row">
        <ActionButton label="Confirm" scope="control" kind="primary" run={(key) => api.confirmKnowledge(send(), item.ref.id, { idempotency_key: key })} reread={[paths.attentionItems(), paths.listKnowledge()]} />
        <ActionButton label="Reject" scope="control" run={(key) => api.rejectKnowledge(send(), item.ref.id, { idempotency_key: key })} reread={[paths.attentionItems(), paths.listKnowledge()]} />
      </div>
    </div>
  );
}
