// A folder on the computer that runs Archeus, typed with suggestions (row 32):
// the slash menu's combobox pattern. The reads are sent directly, never through
// the cache: folder names are not to be kept in the offline snapshot.
import { useEffect, useId, useState } from 'react';
import { api, type FolderSuggestions } from '../api/generated.ts';
import { useConn } from '../data/cache.ts';
import { canCommand } from '../data/connection.ts';
import { send } from '../data/core.ts';
import { useMe } from './ui.tsx';
import { pressed } from '../nav/keys.ts';

/** Let typing settle before Core is asked. */
const WAIT_MS = 150;

export function FolderField({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const id = useId();
  const { can } = useMe();
  const live = canCommand(useConn().conn) && can('admin');
  const [focus, setFocus] = useState(false);
  const [shut, setShut] = useState(false); // Escape: closed until the text moves
  const [at, setAt] = useState(-1);
  const [got, setGot] = useState<{ text: string; a: FolderSuggestions } | null>(null);

  useEffect(() => {
    if (!focus || !live) return;
    let old = false;
    const t = setTimeout(() => {
      api.folderSuggestions(send(), { text: value }).then(
        (a) => { if (!old) setGot({ text: value, a }); },
        () => { if (!old) setGot(null); }, // no suggestion: the path is typed as before
      );
    }, WAIT_MS);
    return () => { old = true; clearTimeout(t); };
  }, [value, focus, live]);

  const dirs = got?.a.dirs ?? [];
  const open = focus && !shut && dirs.length > 0;
  const sel = open && at < dirs.length ? at : -1;
  const type = (v: string) => { onChange(v); setShut(false); setAt(-1); };
  const take = (dir: string) => {
    const sep = dir.includes('\\') ? '\\' : '/';
    type(dir.endsWith(sep) ? dir : dir + sep);
  };
  // said only about the text as it is now
  const a = got && got.text === value ? got.a : null;
  const note = a?.reason ?? (a && value.trim() && !a.exists ? 'Not a folder on that computer (yet).' : '');
  const more = a && (a.more || a.cut) ? `${a.more}${a.cut ? ' or so' : ''} more; type more of the name.` : '';

  return (
    <div className="folder-field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={value}
        className="mono"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={open}
        aria-controls={open ? `${id}-list` : undefined}
        aria-activedescendant={sel >= 0 ? `${id}-${sel}` : undefined}
        aria-describedby={`${id}-note`}
        autoComplete="off"
        spellCheck={false}
        onFocus={() => { setFocus(true); setShut(false); }}
        onBlur={() => setFocus(false)}
        onChange={(e) => type(e.target.value)}
        onKeyDown={(e) => {
          const what = pressed('folder', e.key);
          if ((what === 'next' || what === 'previous') && dirs.length) {
            e.preventDefault();
            setShut(false);
            const step = what === 'next' ? 1 : -1;
            setAt(sel < 0 && step < 0 ? dirs.length - 1 : (sel + step + dirs.length) % dirs.length);
          } else if (what === 'take' && sel >= 0) {
            e.preventDefault();
            take(dirs[sel]);
          } else if (what === 'complete' && sel >= 0) {
            take(dirs[sel]); // focus moves on as usual
          } else if (what === 'dismiss' && open) {
            e.preventDefault();
            setShut(true);
          }
        }}
      />
      {open ? (
        <ul className="slash-menu" role="listbox" id={`${id}-list`} aria-label="Folders">
          {dirs.map((d, i) => (
            <li
              key={d}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === sel}
              className={i === sel ? 'slash-row mono on' : 'slash-row mono'}
              ref={i === sel ? (el) => el?.scrollIntoView({ block: 'nearest' }) : undefined}
              onMouseDown={(e) => e.preventDefault()} // a tap picks; focus stays in the field
              onClick={() => take(d)}
            >
              {d}
            </li>
          ))}
        </ul>
      ) : null}
      <p className="hint" id={`${id}-note`} role="status">
        {[note, more].filter(Boolean).join(' ')}
      </p>
    </div>
  );
}
