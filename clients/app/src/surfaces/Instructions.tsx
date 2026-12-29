// An account's global CLAUDE.md (fyq1768) and a project's (fyq1773): read it by
// part with its cost, edit it, bring an earlier version back. The text stays in
// memory on this screen. Unsaved edits outlive leaving the section, and closing
// the page asks first.
import { useEffect, useReducer, useState } from 'react';
import { paths, api, type AccountList, type ClaudeMd, type LoadedClaudeMd } from '../api/generated.ts';
import { store, useRead } from '../data/cache.ts';
import { explain } from '../data/commands.ts';
import { send } from '../data/core.ts';
import { editor, typed, type Draft } from '../state/instructions.ts';
import { ago } from '../state/present.ts';
import { ActionButton, Empty, Fresh, Loadable, Section, Skeleton, useMe } from '../components/ui.tsx';

/** Whose file: an account's or a project's. The two answer with the same shapes. */
interface Owner {
  id: string;
  path: string;
  version: (v: string) => string;
  project: boolean;
  none: string;
}

const account = (id: string): Owner => ({
  id,
  path: paths.getClaudeMd(id),
  version: (version) => paths.getClaudeMd(id, { version }),
  project: false,
  none: 'This account has no CLAUDE.md yet. Saving creates it.',
});

const project = (id: string): Owner => ({
  id,
  path: paths.getProjectClaudeMd(id),
  version: (version) => paths.getProjectClaudeMd(id, { version }),
  project: true,
  none: 'This project has no CLAUDE.md yet. Write your own text and save to create it.',
});

const drafts = new Map<string, Draft>(); // by account or project id
addEventListener('beforeunload', (e) => {
  if (drafts.size) e.preventDefault();
});
store.subscribeConn(() => {
  if (store.conn.conn === 'unauthenticated' || store.conn.conn === 'revoked') drafts.clear();
});

export function Instructions() {
  const { me, can } = useMe();
  if (!me) return <Skeleton what="this client" />;
  if (!can('admin')) return <Empty>This client does not hold the “admin” scope, so it cannot read or change a CLAUDE.md.</Empty>;
  return <Accounts />;
}

/** The section on a project's page. `root` is the folder whose file it is. */
export function ProjectInstructions({ id, root }: { id: string; root: string }) {
  const { me, can } = useMe();
  if (!me) return <Skeleton what="this client" />;
  return (
    <>
      {can('admin') ? <Loaded key={id} id={id} /> : null}
      <Section title="CLAUDE.md">
        {can('admin') ? (
          <div id={EDITOR}>
            <p className="hint instructions-note">
              Claude Code loads <span className="mono">CLAUDE.md</span> from <span className="mono">{root}</span> in every session of this project. It belongs to your repository: a save or a restore is an uncommitted change of yours, and Archeus commits nothing.
            </p>
            <File key={id} owner={project(id)} />
          </div>
        ) : (
          <Empty>This client does not hold the “admin” scope, so it cannot read or change a CLAUDE.md.</Empty>
        )}
      </Section>
    </>
  );
}

const EDITOR = 'project-claude-md';

type LoadedFile = LoadedClaudeMd['files'][number];

const UNREAD: Record<NonNullable<LoadedFile['unread']>, string> = {
  link: 'a link or junction: not followed',
  too_large: 'larger than 256 KiB: not read',
  network: 'on a network or device path: not looked at',
  no_permission: 'no permission to read it',
  not_a_file: 'not an ordinary file',
  unreadable: 'cannot be read',
  time: 'not looked at: the time limit ran out',
};

const KIND = { account: 'Account file', parent: 'Parent folder', project: 'Project', local: 'Local', agents: 'AGENTS.md' } as const;

const agents = (reads: boolean | null) =>
  reads === null
    ? 'Not known whether Claude Code reads it: a CLAUDE.md place was not looked at.'
    : reads
      ? 'Claude Code reads it: there is no CLAUDE.md or CLAUDE.local.md here or above.'
      : 'Claude Code does not read it unless a CLAUDE.md imports it: there is a CLAUDE.md or CLAUDE.local.md here or above.';

function about(f: LoadedFile) {
  const size = f.size === null ? null : `${f.size.toLocaleString('en-US')} bytes`;
  if (f.unread) return [UNREAD[f.unread], size].filter(Boolean).join(' · ');
  return f.exists ? `${size} · ${tokens(f.tokens ?? 0)}` : 'not there';
}

/** Which CLAUDE.md and AGENTS.md files a session here loads (fyq1796): read only, never their text. */
function Loaded({ id }: { id: string }) {
  const path = paths.getLoadedClaudeMd(id);
  const s = useRead<LoadedClaudeMd>(path);
  useReread(path);
  return (
    <Section title="What Claude Code loads here">
      <Fresh snap={s} />
      <Loadable snap={s} what="the list">
        {(d) => {
          // a folder above the project rarely has one: the empty places are counted, not listed
          const shown = d.files.filter((f) => f.kind !== 'parent' || f.exists || f.unread);
          const none = d.files.length - shown.length;
          return (
            <div className="instructions loaded">
              <p className="hint">
                A session you start yourself in the first folder of this project reads these, broadest first; each AGENTS.md says whether it is one of them. Runs that Archeus starts load only the settings sources you switched on.
              </p>
              <ul className="list">
                {shown.map((f, i) => (
                  <li key={i} data-kind={f.kind}>
                    <p>
                      <strong>{f.account === null ? KIND[f.kind] : `${KIND[f.kind]} · ${f.account}`}</strong> <span className="mono">{f.path}</span>
                    </p>
                    <p className="hint">{about(f)}</p>
                    {f.kind === 'agents' ? <p className="hint">{agents(f.claude_reads ?? null)}</p> : null}
                    {f.imports.length ? (
                      <ul className="list">
                        {f.imports.map((m, n) => (
                          <li key={n}>
                            <p>
                              imports <span className="mono">{m.name}</span>: {m.exists === null ? 'not looked at' : m.exists ? 'there' : 'missing'}
                            </p>
                          </li>
                        ))}
                      </ul>
                    ) : null}
                    {f.more_imports ? <p className="hint">and {f.more_imports} more imports, not listed</p> : null}
                    {f.editable ? (
                      <button type="button" className="btn secondary" onClick={() => document.getElementById(EDITOR)?.querySelector('textarea')?.focus()}>
                        Edit this file below
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
              {d.files.some((f) => f.kind === 'account') ? null : <p className="hint">No Claude Code account is registered, so no account file is listed.</p>}
              {none ? <p className="hint">{none} more places in parent folders have no file.</p> : null}
              <p>
                <strong>{tokens(d.tokens).replace('about', 'About')}</strong> in the files read
                {d.per_account ? ', plus the account file of the account a session uses' : ''}. An estimate; imports are not counted.
              </p>
              {d.cut ? <p className="unavailable">The time limit ran out: some were not looked at.</p> : null}
              {d.more_files ? <p className="unavailable">{d.more_files} parent-folder places past the limit of {d.limits.files} are left out.</p> : null}
              <p className="hint">
                Codex and pi follow their own rules: Codex reads AGENTS.md (or an AGENTS.override.md, not listed) from the repository root down, and its guide does not name CLAUDE.md. Claude Code’s own setting “Project instructions” can change its rule. Files under <span className="mono">.claude/rules</span> are loaded too and are not listed. An import inside an imported file is not followed. At most {d.limits.files} files, {d.limits.imports} imports of each and {d.limits.seconds} seconds are looked at.
              </p>
            </div>
          );
        }}
      </Loadable>
    </Section>
  );
}

function Accounts() {
  const s = useRead<AccountList>(paths.listAccounts());
  const [picked, setPicked] = useState('');
  return (
    <Loadable snap={s} what="the accounts">
      {(l) => {
        const claude = l.accounts.filter((a) => a.harness_id === 'claude_code');
        const id = claude.some((a) => a.id === picked) ? picked : claude[0]?.id;
        if (!id) return <Empty>No Claude Code account is registered. Add one under Resources.</Empty>;
        return (
          <>
            <div className="form">
              <label>
                Account
                <select value={id} onChange={(e) => setPicked(e.target.value)}>
                  {claude.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.label}
                      {drafts.has(a.id) ? ' (unsaved changes)' : ''}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <Section title="Global CLAUDE.md">
              <p className="hint">Claude Code reads this file in every session of this account. Saving keeps what was there as an earlier version.</p>
              <File key={id} owner={account(id)} />
            </Section>
          </>
        );
      }}
    </Loadable>
  );
}

/** These files are edited outside Archeus too: read again on opening and on coming back. */
function useReread(path: string) {
  useEffect(() => {
    const again = () => void store.fetch(path);
    again();
    addEventListener('focus', again);
    return () => removeEventListener('focus', again);
  }, [path]);
}

/** What a save or a restore makes stale. */
const stale = (owner: Owner) => (owner.project ? [owner.path, paths.getLoadedClaudeMd(owner.id)] : [owner.path]);

function File({ owner }: { owner: Owner }) {
  const s = useRead<ClaudeMd>(owner.path);
  useReread(owner.path);
  return (
    <>
      <Fresh snap={s} />
      {s.data && s.error ? (
        <p className="unavailable" role="alert">
          the file cannot be read now: {explain(s.error)}
        </p>
      ) : null}
      <Loadable snap={s} what="the file">
        {(d) => <Editor owner={owner} disk={d} />}
      </Loadable>
    </>
  );
}

// One button per command, each naming its own call: the design gate reads the command from here.
function SaveButton({ owner, disabled, body, saved }: { owner: Owner; disabled: string | null; body: { base_hash: string; text: string }; saved: (hash: string) => Promise<void> }) {
  const shared = { scope: 'admin' as const, kind: 'primary' as const, disabled, sig: `${body.base_hash}\n${body.text}`, reread: stale(owner) };
  const done = (out: { hash: string }) => saved(out.hash);
  return owner.project ? (
    <ActionButton label="Save" {...shared} run={(key) => api.saveProjectClaudeMd(send(), owner.id, { ...body, idempotency_key: key }).then(done)} />
  ) : (
    <ActionButton label="Save" {...shared} run={(key) => api.saveClaudeMd(send(), owner.id, { ...body, idempotency_key: key }).then(done)} />
  );
}

function RestoreButton({ owner, disabled, body }: { owner: Owner; disabled: string | null; body: { base_hash: string; version: string } }) {
  const shared = {
    scope: 'admin' as const,
    disabled,
    confirm: 'Put this version back? The file as it is now is kept as an earlier version, so you can undo it. Machine-written blocks stay as they are now.',
    sig: `${body.base_hash} ${body.version}`,
    reread: stale(owner),
  };
  return owner.project ? (
    <ActionButton label="Restore" {...shared} run={(key) => api.restoreProjectClaudeMd(send(), owner.id, { ...body, idempotency_key: key })} />
  ) : (
    <ActionButton label="Restore" {...shared} run={(key) => api.restoreClaudeMd(send(), owner.id, { ...body, idempotency_key: key })} />
  );
}

const tokens = (n: number) => `about ${n.toLocaleString('en-US')} token${n === 1 ? '' : 's'}`;

/** What each part costs, and the tool blocks as they are: read-only. */
function Parts({ disk }: { disk: ClaudeMd }) {
  if (!disk.parts.length) return null;
  return (
    <>
      <h3>Cost in every session: {tokens(disk.parts.reduce((n, p) => n + p.tokens, 0))}</h3>
      <p className="hint">An estimate.{disk.parts.some((p) => p.block) ? ' A tool’s block is shown here as it is, and a save never changes it: edit only your own text below.' : null}</p>
      <ul className="list">
        {disk.parts.map((p, i) => (
          <li key={i} data-part={p.block ?? 'own'}>
            {p.block ? (
              <details>
                <summary>
                  {p.block}, written by a tool · {tokens(p.tokens)}
                </summary>
                <pre tabIndex={0}>{p.text}</pre>
              </details>
            ) : (
              <>Your own text · {tokens(p.tokens)}</>
            )}
          </li>
        ))}
      </ul>
      {disk.imports.length ? <p className="hint">Not counted, the files this one imports: {disk.imports.join(', ')}</p> : null}
    </>
  );
}

function Editor({ owner, disk }: { owner: Owner; disk: ClaudeMd }) {
  const { id, path } = owner;
  const [, redraw] = useReducer((n: number) => n + 1, 0);
  const put = (d: Draft | null) => {
    if (d) drafts.set(id, d);
    else drafts.delete(id);
    redraw();
  };
  const e = editor(disk, drafts.get(id));

  // what was typed while it saved stays, now based on what was saved
  async function saved(hash: string) {
    await store.fetch(path);
    const now = drafts.get(id);
    put(!now || now.text === e.text ? null : { text: now.text, base: hash });
  }

  return (
    <div className="instructions">
      {!disk.exists ? <Empty>{owner.none}</Empty> : null}
      <Parts disk={disk} />
      {e.changedElsewhere ? (
        <div className="unavailable" role="alert">
          <p>The file changed on disk after you started editing. Your edits are kept here and nothing has been written.</p>
          <details>
            <summary>Show the file as it is now</summary>
            <pre tabIndex={0}>{disk.text}</pre>
          </details>
          <div className="row">
            <button type="button" className="btn secondary" onClick={() => put({ text: e.text, base: disk.hash })}>
              Keep my edits, to save over it
            </button>
            <button type="button" className="btn secondary" onClick={() => put(null)}>
              Discard my edits
            </button>
          </div>
        </div>
      ) : null}
      <label>
        Contents
        <textarea rows={18} spellCheck={false} value={e.text} onChange={(x) => put(typed(disk, drafts.get(id), x.target.value))} />
      </label>
      <div className="row">
        <SaveButton
          owner={owner}
          disabled={e.changedElsewhere ? 'The file changed on disk: choose what to keep above.' : !e.dirty ? 'Nothing to save.' : null}
          body={{ base_hash: e.base, text: e.text }}
          saved={saved}
        />
        {e.dirty && !e.changedElsewhere ? (
          <>
            <button type="button" className="btn secondary" onClick={() => put(null)}>
              Discard my edits
            </button>
            <span className="hint" role="status">
              Unsaved changes
            </span>
          </>
        ) : null}
      </div>
      <Versions owner={owner} disk={disk} dirty={e.dirty} />
    </div>
  );
}

function Versions({ owner, disk, dirty }: { owner: Owner; disk: ClaudeMd; dirty: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <>
      <h3>Earlier versions</h3>
      {disk.versions.length ? (
        <ul className="list">
          {disk.versions.map((v) => (
            <li key={v.id} data-version={v.id}>
              <div className="row">
                <time dateTime={v.at} title={v.at}>
                  Replaced {ago(v.at)}
                </time>
                <span className="hint">{v.size.toLocaleString('en-US')} bytes</span>
                <button type="button" className="btn secondary" aria-expanded={open === v.id} onClick={() => setOpen(open === v.id ? null : v.id)}>
                  {open === v.id ? 'Hide' : 'View'}
                </button>
                <RestoreButton owner={owner} disabled={dirty ? 'Save or discard your edits first.' : null} body={{ base_hash: disk.hash, version: v.id }} />
              </div>
              {open === v.id ? <Version path={owner.version(v.id)} /> : null}
            </li>
          ))}
        </ul>
      ) : (
        <Empty>No earlier version yet: one is kept each time you save over the file.</Empty>
      )}
    </>
  );
}

function Version({ path }: { path: string }) {
  const s = useRead<ClaudeMd>(path);
  return (
    <Loadable snap={s} what="that version">
      {(d) => <pre tabIndex={0}>{d.version?.text}</pre>}
    </Loadable>
  );
}
