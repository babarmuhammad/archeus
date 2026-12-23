// Usage (fyq1766): what the usage ledger came to, grouped as the reader picks.
// Read only; every figure is Core's, and no price is worked out here.
import { useState } from 'react';
import { paths, type AccountList, type ProjectList, type Usage as UsageT } from '../api/generated.ts';
import { useRead } from '../data/cache.ts';
import { objectHref } from '../nav/destinations.ts';
import { GROUPS, newestFirst, usageFigures, type GroupBy } from '../state/usage.ts';
import { AccountName, Details, Empty, Fresh, Loadable, RefLabel, Section } from '../components/ui.tsx';

export function Usage() {
  const [by, setBy] = useState<GroupBy>('account');
  const s = useRead<UsageT>(paths.usageBy({ by }));
  return (
    <Section title="Usage" actions={<Fresh snap={s} />}>
      <p className="hint">What Archeus itself used: its missions and its own calls. Use outside Archeus is not counted.</p>
      <div className="form">
        <label>
          Group by
          <select value={by} onChange={(e) => setBy(e.target.value as GroupBy)}>
            {GROUPS.map((g) => (
              <option key={g.by} value={g.by}>
                {g.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <Loadable snap={s} what="the usage">
        {(u) =>
          u.rows.length ? (
            <ul className="list">
              {newestFirst(u.rows, by).map((r) => {
                const key = (r as unknown as Record<string, string | null>)[by];
                return (
                  <li key={key ?? ''} data-usage={key ?? ''}>
                    <div className="usage-name">
                      <Name by={by} id={key} />
                    </div>
                    <dl className="resources">
                      {usageFigures(r).map(([k, v]) => (
                        <div key={k}>
                          <dt>{k}</dt>
                          <dd className="mono">{v}</dd>
                        </div>
                      ))}
                    </dl>
                  </li>
                );
              })}
            </ul>
          ) : (
            <Empty>No usage recorded yet.</Empty>
          )
        }
      </Loadable>
    </Section>
  );
}

function Name({ by, id }: { by: GroupBy; id: string | null }) {
  if (id === null) return <>Not attributed to {by === 'day' ? 'a day' : `any ${by}`}</>;
  if (by === 'account') return <KnownAccount id={id} />;
  if (by === 'project') return <ProjectName id={id} />;
  if (by === 'mission')
    return (
      <a href={objectHref('mission', id)}>
        <RefLabel kind="mission" id={id} />
      </a>
    );
  return <>{id}</>;
}

// two keys nobody here can name must not read as the same row: the key stays behind Details
function KnownAccount({ id }: { id: string }) {
  const s = useRead<AccountList>(paths.listAccounts());
  return (
    <>
      <AccountName id={id} />
      {s.data && !s.data.accounts.some((x) => x.id === id) ? <Details rows={[['Account key', id]]} /> : null}
    </>
  );
}

function ProjectName({ id }: { id: string }) {
  const s = useRead<ProjectList>(paths.listProjects());
  const p = s.data?.projects.find((x) => x.id === id);
  if (p) return <>{p.name}</>;
  return s.data ? (
    <>
      a project not listed here
      <Details rows={[['Project id', id]]} />
    </>
  ) : (
    <>…</>
  );
}
