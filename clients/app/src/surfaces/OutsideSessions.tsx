// Conversations of a registered account that Archeus has no record of: found on
// the computer that runs Archeus, and added as sessions one at a time.
import { useState } from 'react';
import { api, paths, type AccountList, type OutsideConversations, type SessionOutcome } from '../api/generated.ts';
import { useRead } from '../data/cache.ts';
import { tupleKey } from '../data/commands.ts';
import { send } from '../data/core.ts';
import { href, objectHref } from '../nav/destinations.ts';
import { ago } from '../state/present.ts';
import { ActionButton, Empty, Loadable, useMe } from '../components/ui.tsx';

const WHY: Record<string, string> = {
  unsupported: 'Archeus cannot list the conversations of this account’s tool.',
  no_folder: 'This account’s folder is not on this computer.',
  unreadable: 'This account’s folder could not be read.',
};

type Ask = { account: string; folder: string; q: string; deleted: boolean; offset: number };

export function OutsideSessions() {
  const { can } = useMe();
  const [open, setOpen] = useState(false);
  if (!can('control')) return null;
  return (
    <details className="details" data-outside="" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Conversations started outside Archeus</summary>
      {open ? <Chooser /> : null}
    </details>
  );
}

function Chooser() {
  const as = useRead<AccountList>(paths.listAccounts());
  const [account, setAccount] = useState('');
  const [folder, setFolder] = useState('');
  const [q, setQ] = useState('');
  const [deleted, setDeleted] = useState(false);
  const [asked, setAsked] = useState<Ask | null>(null);
  const [added, setAdded] = useState<{ id: string; title: string }[]>([]);
  return (
    <Loadable snap={as} what="the accounts">
      {({ accounts }) => {
        if (!accounts.length)
          return (
            <Empty>
              No account is registered. <a href={href({ view: 'control', section: 'resources' })}>Add one in Control › Resources</a>, then come back.
            </Empty>
          );
        const chosen = accounts.find((a) => a.id === account) ?? accounts[0]!;
        return (
          <>
            <p className="hint">Adding one makes it a session here. It starts nothing and changes nothing in the account’s folder.</p>
            <form
              className="form"
              onSubmit={(e) => {
                e.preventDefault();
                setAsked({ account: chosen.id, folder: folder.trim(), q: q.trim(), deleted, offset: 0 });
              }}
            >
              <label>
                Account
                <select value={chosen.id} onChange={(e) => setAccount(e.target.value)}>
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {String(a.label)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Folder contains
                <input value={folder} onChange={(e) => setFolder(e.target.value)} />
              </label>
              <label>
                Title contains
                <input type="search" value={q} onChange={(e) => setQ(e.target.value)} />
              </label>
              <label className="check">
                <input type="checkbox" checked={deleted} onChange={(e) => setDeleted(e.target.checked)} /> Show the ones deleted in Archeus
              </label>
              <button type="submit" className="btn secondary action">
                Show conversations
              </button>
            </form>
            {added.length ? (
              <ul className="rows" role="status">
                {added.map((x) => (
                  <li key={x.id} className="row-item" data-added={x.id}>
                    <a className="row-link" href={objectHref('session', x.id)}>
                      <span className="title">Added: {x.title}</span>
                    </a>
                  </li>
                ))}
              </ul>
            ) : null}
            {asked ? (
              <Found
                key={tupleKey(asked)}
                asked={asked}
                harness={accounts.find((a) => a.id === asked.account)?.harness_id ?? ''}
                page={(offset) => setAsked({ ...asked, offset })}
                onAdded={(x) => setAdded((of) => [...of.filter((y) => y.id !== x.id), x])}
              />
            ) : null}
          </>
        );
      }}
    </Loadable>
  );
}

function Found({ asked, harness, page, onAdded }: { asked: Ask; harness: string; page: (offset: number) => void; onAdded: (x: { id: string; title: string }) => void }) {
  const { can } = useMe();
  const path = paths.outsideConversations(asked.account, { folder: asked.folder || undefined, q: asked.q || undefined, offset: asked.offset || undefined, deleted: asked.deleted || undefined });
  const found = useRead<OutsideConversations>(path);
  return (
    <Loadable snap={found} what="the conversations">
      {(l) => {
        if (l.status !== 'ok') return <Empty>{WHY[l.status]}</Empty>;
        return (
          <>
            {l.cut ? <p className="warn" role="status">There are too many to look through at once, so this list is not complete.</p> : null}
            {l.links ? <p className="hint">{l.links} linked files or folders were not followed.</p> : null}
            {l.deleted && !asked.deleted ? <p className="hint">{l.deleted} more were deleted in Archeus and are not listed.</p> : null}
            {l.conversations.length ? (
              <ul className="rows">
                {l.conversations.map((c) => (
                  <li key={c.ref} className="row-item" data-conversation={c.ref}>
                    <div className="row-link">
                      <span className="title">{c.title || '(no title)'}</span>
                      <span className="status">
                        {c.project ?? 'no project'} · used {ago(c.last_used)} · <span className="mono">{c.folder}</span>
                      </span>
                      {c.folder_gone ? <span className="warn">Its folder is no longer there: it can be added, not resumed.</span> : null}
                      {c.folder_unchecked ? <span className="hint">Its folder is on a network drive or behind a link to one, so it was not checked.</span> : null}
                      {c.held_by != null ? <span className="warn">Already in Archeus under the account “{c.held_by}”.</span> : <ActionButton
                        label="Add to Archeus"
                        scope="control"
                        disabled={c.project_id || can('admin') ? null : 'Its folder is in no project, so only an administrator can add it.'}
                        run={(key) => api.createSession(send(), { harness_id: harness, account_id: asked.account, provider_session_ref: c.ref, project_id: c.project_id, idempotency_key: key })}
                        sig={c.ref}
                        onDone={(out) => onAdded({ id: (out as SessionOutcome).id, title: c.title || '(no title)' })}
                        reread={[paths.listSessions(), path]}
                      />}
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty>{l.next_offset === null ? 'None found.' : 'None on this page.'}</Empty>
            )}
            {l.next_offset !== null ? (
              <button type="button" className="btn secondary" onClick={() => page(l.next_offset!)}>
                Next page
              </button>
            ) : null}
          </>
        );
      }}
    </Loadable>
  );
}
