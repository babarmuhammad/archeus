// fyq1802: one place per tool. The answer is state/toolsetup.ts's; this only draws it.
import { useState } from 'react';
import { api, paths, type AccountList, type HarnessList, type ProviderTermsList, type UpdateList, type UpdateOpened } from '../api/generated.ts';
import { useRead } from '../data/cache.ts';
import { send } from '../data/core.ts';
import { ago } from '../state/present.ts';
import { TOOL_STATES, toolSetup } from '../state/toolsetup.ts';
import { ActionButton, Empty, KV, Loadable, Section, useMe } from '../components/ui.tsx';

/** The tool's own updater in a window on the computer running Archeus (fyq1811); `confirm` is Core's. */
function Update({ tool, confirm, label }: { tool: string; confirm: string; label: string }) {
  const { me, local } = useMe();
  const [said, setSaid] = useState('');
  if (!me) return null;
  if (!local) return <p className="hint">{label} on the computer running Archeus: its window opens there.</p>;
  return (
    <>
      <ActionButton label={label} scope="admin" confirm={confirm} run={() => { setSaid(''); return api.runUpdate(send(), tool, {}); }} onDone={(out) => setSaid((out as UpdateOpened).text)} />
      {said ? (
        <>
          <p role="status">{said}</p>
          <ActionButton label="Check for updates" scope="control" run={() => api.checkUpdates(send(), {})} reread={[paths.listUpdates()]} />
        </>
      ) : null}
    </>
  );
}

export function ToolSetup() {
  const h = useRead<HarnessList>(paths.listHarnesses());
  const u = useRead<UpdateList>(paths.listUpdates());
  const a = useRead<AccountList>(paths.listAccounts());
  const t = useRead<ProviderTermsList>(paths.listProviderTerms());
  // an answer while a read is still on its way would say "not known" and then change
  const waiting = [h, u, a, t].find((s) => s.data === undefined && !s.error);
  const tools = toolSetup(h.data?.harnesses ?? null, u.data?.tools ?? null, a.data?.accounts ?? null, t.data?.provider_terms ?? null);
  return (
    <Section title="Can Archeus use it?">
      {waiting ? (
        <Loadable<unknown> snap={waiting} what="the tools">{() => null}</Loadable>
      ) : tools.length ? (
        <ul className="list">
          {tools.map((x) => (
            <li key={x.id} data-tool-setup={x.id} data-state={x.state}>
              <h3>
                {x.name}: {TOOL_STATES[x.state]}
              </h3>
              <p>{x.why}</p>
              <p className="break">
                <strong>Next:</strong> {x.next}
              </p>
              {x.update?.confirm ? <Update tool={x.id} confirm={x.update.confirm} label={x.update.state === 'no_check' ? 'Run its updater' : 'Update'} /> : null}
              <KV
                rows={[
                  ['Version', x.update ? `${x.update.installed ?? '—'} · newest known ${x.update.newest ?? '—'} · ${x.update.status}${x.update.checked_at ? `, checked ${ago(x.update.checked_at)}` : ''}` : '—'],
                  ['Looks for', x.programs.join(', ') || '—'],
                  ['Archeus can', x.can.join(', ') || '—'],
                  ['Accounts', x.accounts.length ? x.accounts.map((line) => <div key={line}>{line}</div>) : '—'],
                ]}
              />
            </li>
          ))}
        </ul>
      ) : (
        <Empty>The list of tools could not be read.</Empty>
      )}
    </Section>
  );
}
