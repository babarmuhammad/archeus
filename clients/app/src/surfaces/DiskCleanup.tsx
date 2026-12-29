// P22-43: Control > About. Looking removes nothing; removing takes exactly the
// list on screen, after one confirmation. Old conversations are left out until
// ticked.
import { useState } from 'react';
import { api, type DiskPreview, type DiskResult } from '../api/generated.ts';
import { send } from '../data/core.ts';
import { ActionButton, Section } from '../components/ui.tsx';

const size = (n: number) => {
  for (const unit of ['B', 'KB', 'MB']) {
    if (n < 1024) return `${unit === 'B' ? n : n.toFixed(1)}\u00a0${unit}`;
    n /= 1024;
  }
  return `${n.toFixed(1)}\u00a0GB`;
};
const count = (n: number) => `${n} ${n === 1 ? 'file' : 'files'}`;

export function DiskCleanup() {
  const [list, setList] = useState<DiskPreview | null>(null);
  const [done, setDone] = useState<DiskResult | null>(null);
  const [caches, setCaches] = useState(true);
  const [chats, setChats] = useState(false);
  const [running, setRunning] = useState<string | null>(null);
  const [wait, setWait] = useState<'running' | 'removing' | null>(null);

  const ready = list?.state === 'ready' ? list : null;
  const groups: ('caches' | 'conversations')[] = [];
  if (ready && caches && ready.caches.files) groups.push('caches');
  if (ready && chats && ready.conversations.files) groups.push('conversations');
  const files = groups.reduce((n, g) => n + ready![g].files, 0);
  const total = `${count(files)} (${size(groups.reduce((n, g) => n + ready![g].bytes, 0))})`;
  const talk = groups.includes('conversations')
    ? `Old conversations among them: ${ready!.conversations.files}. They cannot be brought back. `
    : '';

  return (
    <Section title="Disk clean-up">
      <p className="hint">File snapshots, paste caches and old conversations that Claude Code leaves behind. Looking removes nothing.</p>
      {done ? (
        <div role="status">
          <p>
            Removed {count(done.removed)} ({size(done.bytes)}). {done.kept} kept because they changed or are in use, {done.failed} could not be removed.
          </p>
          {done.stopped ? <p className="unavailable">The removal stopped before the end. Look again for what is left.</p> : null}
          {done.skipped.map((x, i) => (
            <p key={i}>
              {x.account} skipped: {x.why}
            </p>
          ))}
        </div>
      ) : null}
      {wait ? <p role="status">{wait === 'removing' ? 'A removal is running. Look again in a moment to see what it did.' : 'Still looking. Press the button again in a moment.'}</p> : null}
      {ready?.accounts.map((a, i) => (
        <div key={i} data-account={a.account}>
          <h3>{a.account}</h3>
          {a.skipped ? (
            <p className="unavailable">Skipped: {a.skipped}.</p>
          ) : (
            <p className="muted">
              Older than {a.days} days ({a.days_from === 'settings' ? 'your Claude Code setting, cleanupPeriodDays' : 'the Claude Code default'}).
            </p>
          )}
          {a.linked.map((s) => (
            <p key={s} className="unavailable">
              {s}: skipped: linked folder.
            </p>
          ))}
          {!a.skipped && !a.linked.length && !a.caches.length && !a.conversations.length ? <p className="empty">Nothing to remove.</p> : null}
          {a.caches.length ? (
            <table className="grid versions">
              <thead>
                <tr>
                  <th scope="col">Caches and snapshots</th>
                  <th scope="col">Files</th>
                  <th scope="col">Size</th>
                </tr>
              </thead>
              <tbody>
                {a.caches.map((s) => (
                  <tr key={s.store}>
                    <th scope="row">{s.store}</th>
                    <td>{s.files}</td>
                    <td>{size(s.bytes)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
          {a.conversations.length ? (
            <table className="grid versions">
              <thead>
                <tr>
                  <th scope="col">Old conversation, last written</th>
                  <th scope="col">Project folder</th>
                  <th scope="col">Size</th>
                </tr>
              </thead>
              <tbody>
                {a.conversations.map((c, j) => (
                  <tr key={j}>
                    <td>{c.date}</td>
                    <td>{c.project}</td>
                    <td>{size(c.bytes)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </div>
      ))}
      {ready && ready.caches.files + ready.conversations.files ? (
        <fieldset>
          <legend>What to remove</legend>
          <label className="check">
            <input type="checkbox" checked={caches && !!ready.caches.files} disabled={!ready.caches.files} onChange={(e) => setCaches(e.target.checked)} /> Caches and snapshots: {count(ready.caches.files)}, {size(ready.caches.bytes)}
          </label>
          <label className="check">
            <input type="checkbox" checked={chats && !!ready.conversations.files} disabled={!ready.conversations.files} onChange={(e) => setChats(e.target.checked)} /> Old conversations: {count(ready.conversations.files)}, {size(ready.conversations.bytes)}
          </label>
        </fieldset>
      ) : null}
      {running && running === ready?.preview_id ? <p role="status">Still removing. Press the button again to see what happened.</p> : null}
      <div className="row">
        <ActionButton
          label="Look for leftovers"
          scope="control"
          run={() => api.previewDiskCleanup(send(), {})}
          onDone={(out) => {
            const p = out as DiskPreview;
            // a list and an outcome on screen stay until there is a new list to show
            if (p.state !== 'ready') return setWait(p.state);
            setWait(null);
            setList(p);
            setDone(p.removal ?? null);
            setCaches(true);
            setChats(false);
            setRunning(null);
          }}
        />
        {ready && files ? (
          <ActionButton
            key={`${ready.preview_id} ${groups.join()}`}
            label={`Remove ${total}`}
            scope="admin"
            kind="danger"
            confirm={`Remove the ${total} listed above? ${talk}This cannot be undone.`}
            run={(key) => api.applyDiskCleanup(send(), { preview_id: ready.preview_id!, groups, idempotency_key: key })}
            onDone={(out) => {
              const r = out as DiskResult;
              if (r.state !== 'done') return setRunning(ready.preview_id);
              setDone(r);
              setList(null);
              setWait(null);
            }}
          />
        ) : null}
      </div>
    </Section>
  );
}
