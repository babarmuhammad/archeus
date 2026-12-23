// Rows 33-35 (Q469; ADR-0049): what one account or project has, whether the runs
// Archeus starts load each thing, and its switch. Every word about an item is
// Core's; names and counts only.
import { useState } from 'react';
import { paths, api, type AccountList, type Loadable as Listing, type LoadableItem, type ProjectList } from '../api/generated.ts';
import { useRead } from '../data/cache.ts';
import { send } from '../data/core.ts';
import { ActionButton, Empty, Fresh, Loadable, Section, useMe } from '../components/ui.tsx';

const TITLE = 'What runs started by Archeus may load';
const KIND: Record<LoadableItem['kind'], string> = {
  source: 'settings',
  plugin: 'plugin',
  mcp: 'MCP server',
  context: 'added to prompts',
  verify: 'added to verification',
};

export function Loadables() {
  const { can } = useMe();
  const a = useRead<AccountList>(paths.listAccounts());
  const p = useRead<ProjectList>(paths.listProjects());
  return (
    <Section title={TITLE}>
      <p className="hint">
        A run Archeus starts loads none of these settings, plugins or MCP servers unless they are switched on. Switching changes nothing in Claude Code.
      </p>
      {!can('control') ? (
        <Empty>This client does not hold the “control” scope, so it cannot list what is installed.</Empty>
      ) : (
        <Loadable snap={a} what="the accounts">
          {(al) => (
            <Loadable snap={p} what="the projects">
              {(pl) => <Picker accounts={al.accounts} projects={pl.projects.filter((x) => !x.hidden_at)} />}
            </Loadable>
          )}
        </Loadable>
      )}
    </Section>
  );
}

function Picker({ accounts, projects }: { accounts: AccountList['accounts']; projects: ProjectList['projects'] }) {
  const [picked, setPicked] = useState('');
  const ids = [...accounts.map((x) => x.id), ...projects.map((x) => x.id)];
  const owner = ids.includes(picked) ? picked : ids[0];
  if (!owner) return <Empty>No account or project yet: there is nothing to list.</Empty>;
  return (
    <>
      <label className="field">
        Account or project
        <select value={owner} onChange={(e) => setPicked(e.target.value)}>
          {accounts.length ? (
            <optgroup label="Accounts">
              {accounts.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
            </optgroup>
          ) : null}
          {projects.length ? (
            <optgroup label="Projects">
              {projects.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </optgroup>
          ) : null}
        </select>
      </label>
      <Installed key={owner} owner={owner} />
    </>
  );
}

function Installed({ owner }: { owner: string }) {
  const s = useRead<Listing>(paths.listLoadable({ owner }));
  return (
    <>
      <Fresh snap={s} />
      <Loadable snap={s} what="what is installed">
        {(l) => (
          <>
            {l.notes.map((n) => <p key={n} className="hint">{n}</p>)}
            {l.unreadable.map((u) => (
              <p key={u.file + u.error} role="alert">
                Could not read <span className="mono">{u.file}</span> ({u.error}): what it holds is not listed.
              </p>
            ))}
            {l.items.length ? (
              <ul className="list loadables">
                {l.items.map((x, i) => <Item key={`${x.kind}:${x.name}:${i}`} owner={owner} x={x} />)}
              </ul>
            ) : (
              <Empty>Nothing to switch here.</Empty>
            )}
          </>
        )}
      </Loadable>
    </>
  );
}

function Item({ owner, x }: { owner: string; x: LoadableItem }) {
  // an approval the file outgrew is on neither side: it can be renewed or removed
  const canOn = !x.fixed && !x.on && (!x.opted_in || !!x.digest);
  const title = x.title.startsWith('this ') ? 'T' + x.title.slice(1) : x.title;
  const button = (on: boolean) => (
    <ActionButton
      label={`Switch ${on ? 'on' : 'off'} ${x.title}`}
      scope="admin"
      confirm={on ? x.confirm ?? undefined : undefined}
      sig={String(x.digest)}
      run={(key) =>
        api.setOptIn(send(), {
          owner_id: owner,
          kind: x.kind,
          name: x.name,
          opted_in: on,
          idempotency_key: key,
          ...(on && x.digest ? { shown_digest: x.digest } : {}),
          ...(!on && x.opt_in_id ? { opt_in_id: x.opt_in_id } : {}),
        })
      }
      reread={[paths.listOptIns()]}
    />
  );
  return (
    <li data-loadable={`${x.kind}:${x.name}`}>
      <strong className={x.kind === 'source' ? undefined : 'mono'}>{title}</strong> · {x.state} · {KIND[x.kind]} · {x.from}
      {x.brings ? <p className="hint">Brings {x.brings}</p> : null}
      {x.skills.length ? <p className="hint">Skills: {x.skills.join(', ')}</p> : null}
      {x.elsewhere ? <p className="hint">{x.elsewhere}</p> : null}
      {x.note ? <p className="hint">{x.note}</p> : null}
      {x.fixed ? <p className="hint">{x.fixed}</p> : null}
      {!x.fixed && (canOn || x.opted_in) ? (
        <div className="row">
          {canOn ? button(true) : null}
          {x.opted_in ? button(false) : null}
        </div>
      ) : null}
    </li>
  );
}
