"""Multi-account manager — make running two (or more) Claude accounts easy.

Claude Code picks the account from its config dir (CLAUDE_CONFIG_DIR). Each
account = its own dir with its own login. archeus stores named accounts, lets
you switch the active one, and — the point — **launch a second account in a new
terminal with one key** so both run at the same time.
"""

import math
import os
import subprocess

from . import config as _c
from .ui import menu, text_input, flash, confirm, _cls, pause, pager
from . import render


def _default_dir():
    return os.path.join(_c._USERPROFILE, '.claude')


def same_account_dir(d, active):
    """Is account dir *d* the active setting, compared by normalised path.

    An empty side never matches: normpath('') is '.', a real directory.
    """
    if not (isinstance(d, str) and isinstance(active, str) and d and active):
        return False
    return (os.path.normcase(os.path.normpath(_resolved(d)))
            == os.path.normcase(os.path.normpath(_resolved(active))))


def dir_taken(s, d, name):
    """Is home *d* already another Claude login's (or the default one's)? A second
    account on the same home would share its credentials and its session folders."""
    if same_account_dir(d, _default_dir()):
        return True
    return any(a.get('name') != name and same_account_dir(a.get('dir'), d) for a in _roster(s))


def _accounts(s):
    """[(name, dir, is_active)] — always includes the built-in default account."""
    # env first, as config.get_config_dir resolves it: the list shows the account in force
    active = (os.environ.get('CLAUDE_CONFIG_DIR') or '').strip() or s.get('claude_config_dir', '')
    active = active if isinstance(active, str) else ''
    accts = s.get('accounts')
    out = [('default', '', not active or same_account_dir(_default_dir(), active))]  # '' dir = ~/.claude
    for a in accts if isinstance(accts, list) else []:
        if not isinstance(a, dict):
            continue
        d, name = a.get('dir'), a.get('name', a.get('dir'))
        if isinstance(d, str) and d.strip() and isinstance(name, str) and name:
            out.append((name, d, same_account_dir(d, active)))
    return out


def _roster(s):
    """The dict rows of settings 'accounts'; a hand-edited null, string or stray entry is skipped."""
    accts = s.get('accounts')
    return [a for a in accts if isinstance(a, dict)] if isinstance(accts, list) else []


def _claude_row(s, key):
    """The roster dict a menu key names: the name when unique, else the dir (see _homes_menu)."""
    accts = _roster(s)
    named = [a for a in accts if a.get('name') == key]
    if len(named) == 1:
        return named[0]
    return next((a for a in accts if a.get('dir') == key), None)


def _resolved(d):
    return os.path.expanduser(os.path.expandvars(d)) if d else _default_dir()


def _pick_harness():
    """Which CLI's logins to manage, asked only when there is a choice.

    The same rule the launch target strip and `harnessStrip` use: one CLI is
    not a choice, so a single-harness machine sees exactly the menu it always
    saw.
    """
    from . import harnesses
    hids = [h for h in harnesses.ids()
            if h == harnesses.DEFAULT
            or (h not in harnesses.disabled() and harnesses.exe(h))]
    if len(hids) < 2:
        return hids[0] if hids else harnesses.DEFAULT
    items = [(f"{harnesses.descriptor(h)['label']}  "
              f"{_c.C_DIM}{len(harnesses.homes(h))} login"
              f"{'' if len(harnesses.homes(h)) == 1 else 's'}{_c.C_RESET}", h)
             for h in hids]
    items.append(('Back', None))
    return menu(items, "LOGINS  /  which CLI")


def accounts_menu():
    from . import harnesses
    hid = _pick_harness()
    if hid:
        _homes_menu(hid)


def _homes_menu(hid):
    from . import harnesses
    from .config import load_settings
    label = harnesses.descriptor(hid)['label']
    claude = hid == harnesses.DEFAULT
    while True:
        s = load_settings()
        # Claude Code keeps its own reader: its rows carry an ACTIVE flag and a
        # synthetic default whose dir is '', and both the switch action and the
        # GUI's `resolved` field are written against that shape.
        rows = (_accounts(s) if claude
                else [(n, d, False) for n, d in harnesses.homes(hid)])
        built_in = '' if claude else harnesses.home_dir(hid)
        items = []
        names = [n for n, _d, _a in rows]
        for name, d, active in rows:
            dot = f"{_c.C_OK}●{_c.C_RESET}" if active else '○'
            loc = d or '~/.claude'
            tag = f"  {_c.C_OK}(active){_c.C_RESET}" if active else ''
            key = name if names.count(name) == 1 else d
            items.append((f"{dot} {render.clean(name)}  {_c.C_DIM}{render.trunc(loc, 40)}{_c.C_RESET}{tag}"
                          f"{_rotation_tag(d) if claude else ''}",
                          f'acct:{key}'))
        items += [(f"{'─' * _c.W}", None),
                  (f'＋  Add {"account" if claude else "login"}', '__add__')]
        if claude:
            items.append((f'⇄  Rotation  {_c.C_DIM}({_rotation_summary()}){_c.C_RESET}',
                          '__rotate__'))
            items.append(('⇄  Sync accounts  (level every account up)', '__sync__'))
        items.append(('Back', 'back'))
        sel = menu(items, f"{label.upper()}  /  LOGINS")
        if not sel or sel == 'back':
            return
        if sel == '__add__':
            _add_account(s, hid)
        elif sel == '__rotate__':
            _rotation_menu()
        elif sel == '__sync__':
            _sync_accounts()
        elif sel.startswith('acct:'):
            _account_actions(s, sel[5:], hid, built_in)


# ── account rotation ─────────────────────────────────────────
# The policy lives in rotate.py; this is only its terminal face. Same split
# skills.py uses: a non-interactive core the GUI's job threads can call, and a
# thin menu here — `ui.menu` is NOT bridged onto a job thread, so reaching it
# from one hangs rather than errors.

def _rotation_tag(d):
    """What a login row says about rotation: how full, and whether it is in."""
    from . import rotate
    try:
        pct = rotate.used_pct(d)
        out = '' if rotate.is_enabled(d) else f"  {_c.C_DIM}(out of rotation){_c.C_RESET}"
        if not pct or not math.isfinite(pct):
            return out
        col = _c.C_ERR if rotate.spent(d) else _c.C_DIM
        return f"  {col}{pct:.0f}%{_c.C_RESET}{out}"
    except Exception:
        return ''


def _rotation_summary():
    from . import rotate
    try:
        m = rotate.mode()
        if m == 'off':
            return 'off'
        return f"{'automatic' if m == 'auto' else 'semi'}, switch at {rotate.threshold():.0f}%"
    except Exception:
        return '?'


_MODE_LABELS = (
    ('off', 'Off — never change the account for me'),
    ('ask', 'Semi-automatic — start new work elsewhere, ask before moving a live session'),
    ('auto', 'Fully automatic — also open the successor session by itself'),
)


def _rotation_menu():
    """Mode, threshold, and which logins take part."""
    from . import rotate
    from .config import load_settings, save_settings
    while True:
        st = rotate.state()
        items = [(f"Mode: {_c.C_TITLE}{dict(_MODE_LABELS)[st['mode']]}{_c.C_RESET}", '__mode__'),
                 (f"Switch away at: {_c.C_TITLE}{st['threshold']:.0f}%{_c.C_RESET}"
                  f"  {_c.C_DIM}(100% is what blocks a call; this only stops archeus"
                  f" choosing the account){_c.C_RESET}", '__thr__'),
                 (f"{'─' * _c.W}", None)]
        for a in st['accounts']:
            mark = f"{_c.C_OK}✓{_c.C_RESET}" if a['enabled'] else '·'
            state = (f"{_c.C_ERR}spent{_c.C_RESET}" if a['spent']
                     else '' if not a['signed_in'] or not math.isfinite(a['pct'])
                     else f"{_c.C_DIM}{a['pct']:.0f}%{_c.C_RESET}")
            live = f"  {_c.C_OK}(live){_c.C_RESET}" if a['live'] else ''
            items.append((f"{mark} {render.clean(a['name'])}  {state}{live}", 'acct:' + a['resolved']))
        items += [(f"{'─' * _c.W}", None), ('Back', 'back')]
        sel = menu(items, 'ACCOUNTS  /  ROTATION')
        if not sel or sel == 'back':
            return
        s = load_settings()
        if sel == '__mode__':
            pick = menu([(lbl, key) for key, lbl in _MODE_LABELS] + [('Cancel', None)],
                        'ROTATION  /  MODE')
            if pick:
                s['rotate_mode'] = pick
                if not save_settings(s):
                    flash("Could not save settings", ok=False, secs=2)
                    continue
                rotate.ensure_hook()
        elif sel == '__thr__':
            v = text_input('Switch away at what percent? (50-100)',
                           default=f"{st['threshold']:.0f}")
            try:
                t = float(v)
            except (TypeError, ValueError):
                t = math.nan
            if not math.isfinite(t):
                flash('Not a number', ok=False, secs=1.4)
                continue
            s['rotate_threshold'] = min(100.0, max(50.0, t))
            if not save_settings(s):
                flash("Could not save settings", ok=False, secs=2)
        elif sel.startswith('acct:'):
            d = sel[5:]
            # compared through rotate's own normaliser, not `_resolved`: the
            # list is hand-editable and `~/.claude-work` and `C:\Users\…\
            # .claude-work` must be the same entry or a toggle adds a duplicate
            raw = s.get('rotate_disabled')
            off = [x for x in (raw if isinstance(raw, list) else [])
                   if isinstance(x, str) and rotate._norm(
                       _c.resolve_config_dir(x)) != rotate._norm(d)]
            if rotate.is_enabled(d):        # it was in — take it out
                off.append(d)
            s['rotate_disabled'] = off
            if not save_settings(s):
                flash("Could not save settings", ok=False, secs=2)


def _sync_accounts():
    """Show the per-account diff, then copy the missing items in.

    The diff is shown BEFORE anything is written: what reaches four more
    accounts here is hooks and plugins, which run code every turn.
    """
    from . import provision
    d = provision.diff()
    lines = provision.report(d)
    if d['clean']:
        pager(('ARCHEUS', 'ACCOUNTS', 'SYNC'), lines, hint='ESC back')
        return
    key = pager(('ARCHEUS', 'ACCOUNTS', 'SYNC'), lines,
                hint='a  apply to every account', extra_keys=('a',))
    if key != 'a':
        return
    if not confirm('Copy the missing items into every account?', danger=True):
        return

    def review(name, marketplace):
        from . import plugins
        return plugins.review_plugin(name, marketplace)

    done = provision.apply(d, review=review)
    out = ['  %s  %-12s %-12s %s' % ('OK ' if ok else 'ERR', acct, kind, detail)
           for acct, kind, detail, ok in done] or ['  Nothing to do.']
    pager(('ARCHEUS', 'ACCOUNTS', 'SYNC'), out, hint='ESC back')


def _add_account(s, hid=None):
    from . import harnesses
    from .config import save_settings
    hid = harnesses.descriptor(hid)['id']
    claude = hid == harnesses.DEFAULT
    label = harnesses.descriptor(hid)['label']
    name = text_input("Login name (e.g. work, personal):")
    if not name:
        return
    taken = ([a.get('name') for a in _roster(s)] + ['default']
             if claude else [n for n, _dd in harnesses.homes(hid)])
    if name in taken:
        flash(f"Name '{name}' already in use", ok=False, secs=1.8)
        return
    stem = '.claude' if claude else '.' + hid
    d = text_input(f"{harnesses.descriptor(hid)['home_env']} for this login:",
                   default=os.path.join(_c._USERPROFILE, f'{stem}-{name}'))
    if not d:
        return
    if not os.path.isabs(os.path.expanduser(os.path.expandvars(d))):
        flash("The home must be an absolute path", ok=False, secs=2)
        return
    if not _c.add_dir_ok(d):
        flash("The home must be under your user profile", ok=False, secs=2)
        return
    rd = _resolved(d)
    try:
        os.makedirs(rd, exist_ok=True)
    except Exception as e:
        flash(f"Could not create dir: {e}", ok=False, secs=2)
        return
    if claude:
        if dir_taken(s, d, name):
            flash("That home already belongs to another login", ok=False, secs=2)
            return
        accts = [a for a in _roster(s) if a.get('name') != name]
        accts.append({'name': name, 'dir': d})
        s['accounts'] = accts
    else:
        homes = dict(s.get('homes') or {})
        rows = [r for r in (homes.get(hid) or [])
                if isinstance(r, dict) and r.get('name') != name]
        rows.append({'name': name, 'dir': d})
        homes[hid] = rows
        s['homes'] = homes
    if not save_settings(s):
        flash("Could not save settings", ok=False, secs=2)
        return
    if confirm(f"Log in to '{name}' now? (opens {label})"):
        _login(d, hid)
    else:
        flash(f"Login '{name}' added — sign in later from its row", secs=1.6)


def _is_home_row(r, name, d):
    """A saved non-Claude login row, matched by name AND directory: two rows may
    share a name, and the menu keys such a row by its directory."""
    return (isinstance(r, dict) and r.get('name') == name
            and os.path.abspath(os.path.expanduser(os.path.expandvars(r.get('dir') or '')))
            == os.path.abspath(d))


def _reloaded(s):
    """The settings as they are on disk now, for an action that saves after a prompt. A file
    that is there but does not read as a dict keeps the menu's copy, as the switch arm does."""
    from . import config as _config, jsonstore
    from .config import load_settings
    fresh = jsonstore.load(_config.settings_file, expect=None)
    return load_settings() if isinstance(fresh, dict) else s


def _account_actions(s, name, hid=None, built_in=''):
    from . import harnesses
    from .config import load_settings, save_settings
    hid = harnesses.descriptor(hid)['id']
    claude = hid == harnesses.DEFAULT
    key = name
    if claude:
        # '' is the built-in row's key when an account is also named 'default' (_homes_menu)
        row = None if name == '' else _claude_row(s, name)
        d = (row or {}).get('dir', '')
        name = (row or {}).get('name', name or 'default')
        removable = name != 'default'
    else:
        rows_h = harnesses.homes(hid)
        name, d = next((r for r in rows_h if r[1] == name), None) or next(
            (r for r in rows_h if r[0] == name), (name, ''))
        removable = d != built_in
    acts = []
    # Only Claude Code has an ACTIVE login, because only Claude Code is a CLI
    # archeus itself calls — the statusline, memory extraction and provisioning
    # all resolve `config.config_dir`. Every Codex and pi subprocess archeus
    # spawns already takes a home, so which one a SESSION uses is the launch
    # window's question and there is nothing here to switch.
    if claude:
        acts.append(('Switch active account (this archeus)', 'switch'))
    acts += [('Open in NEW terminal (run in parallel)', 'parallel'),
             ('Log in / re-login here', 'login')]
    if removable:
        acts.append(('Rename', 'rename'))
        acts.append(('Remove from list', 'remove'))
    acts.append(('Cancel', 'cancel'))
    act = menu(acts, f"LOGIN  /  {name}")
    if act == 'switch':
        if not d and name != 'default':
            flash(f"No login named '{name}'", ok=False, secs=1.8)
            return
        # the menu may have waited: take what was saved meanwhile. A file that is there but
        # does not parse is moved aside as a .corrupt copy, so its bytes survive, and the menu's
        # copy is kept rather than defaults (load_settings would reset the settings); a file that
        # cannot be read at all is refused by save_settings
        from . import config as _config, jsonstore
        path = _config.settings_file
        existed = os.path.exists(path)     # before the read: a file created after it is not "absent"
        # expect=None: the caller decides what is a dict; a valid {} comes back as {} and is reloaded
        fresh = jsonstore.load(path, expect=None)
        if isinstance(fresh, dict) or not existed:
            s = load_settings()
            if isinstance(fresh, dict) and name != 'default':     # the login may have been renamed or re-pointed or removed
                d = (_claude_row(s, name) or {}).get('dir', '')
                if not d:
                    flash(f"No login named '{name}'", ok=False, secs=1.8)
                    return
        s['claude_config_dir'] = d
        if not save_settings(s):
            flash("Could not save settings", ok=False, secs=2)
            return
        flash(f"Active account → {name}. Restart archeus to fully apply.", secs=2)
    elif act == 'parallel':
        _open_terminal(d, name, hid)
    elif act == 'login':
        _login(d, hid)
    elif act == 'rename':
        new = text_input("New login name:", default=name)
        if not new or new == name:
            return
        s = _reloaded(s)
        row = _claude_row(s, key) if claude else None
        if claude and row is None:
            flash(f"No login named '{name}'", ok=False, secs=1.8)
            return
        taken = ([a.get('name') for a in _roster(s)] + ['default']
                 if claude else [n for n, _dd in harnesses.homes(hid)])
        if new in taken:
            flash(f"Name '{new}' already in use", ok=False, secs=1.8)
            return
        if claude:
            if row is not None:
                row['name'] = new
        else:
            homes = dict(s.get('homes') or {})
            for r in (homes.get(hid) or []):
                if _is_home_row(r, name, d):
                    r['name'] = new
            s['homes'] = homes
        if not save_settings(s):
            flash("Could not save settings", ok=False, secs=2)
            return
        flash(f"Renamed '{name}' → '{new}' (its directory is unchanged)", secs=1.8)
    elif act == 'remove':
        s = _reloaded(s)
        row = _claude_row(s, key) if claude else None
        if claude and row is None:
            flash(f"No login named '{name}'", ok=False, secs=1.8)
            return
        if claude:
            s['accounts'] = [a for a in _roster(s) if a is not row]
            if same_account_dir(d, s.get('claude_config_dir', '')):
                s['claude_config_dir'] = ''
        else:
            homes = dict(s.get('homes') or {})
            homes[hid] = [r for r in (homes.get(hid) or [])
                          if isinstance(r, dict) and not _is_home_row(r, name, d)]
            s['homes'] = homes
        if not save_settings(s):
            flash("Could not save settings", ok=False, secs=2)
            return
        flash(f"Removed '{name}' (its directory on disk is untouched)", secs=1.8)


#: alias — the implementation moved to config.py so the GUI can install a
#: plugin into one account without importing the TUI (accounts.py imports ui).
def _env_for(d, hid=None):
    """'' means the DEFAULT home of *hid*, not the active one."""
    from . import harnesses
    resolved = _resolved(d) if hid in (None, harnesses.DEFAULT) else (
        d or harnesses.home_dir(hid))
    return _c.account_env(resolved, hid)


def _login(d, hid=None):
    from . import harnesses
    argv = harnesses.login_argv(hid)
    label = harnesses.descriptor(hid)['label']
    if not argv:
        flash(f"{label} not found", ok=False, secs=1.6)
        return
    _cls()
    print(f"\n  Opening {label} under {_resolved(d) if hid in (None, harnesses.DEFAULT) else d}")
    # Claude Code has no login subcommand — you start it and type /login —
    # while `codex login` is the whole flow and exits on its own.
    print("  Use /login to sign in, then exit to return.\n" if not argv[1:]
          else "  Follow the sign-in, then close this when it is done.\n")
    try:
        subprocess.call(argv, env=_env_for(d, hid))
    except Exception as e:
        print(f"\n  Failed: {e}")
        pause("\n  Press Enter…")


def _open_terminal(d, name, hid=None):
    """Launch this CLI for one home in a NEW terminal window so it runs
    alongside the current one (the easy 'two accounts at once')."""
    from . import harnesses, proc
    argv = harnesses.login_argv(hid)
    label = harnesses.descriptor(hid)['label']
    if not argv:
        flash(f"{label} not found", ok=False, secs=1.6)
        return
    _p, err = proc.spawn_terminal(argv, env=_env_for(d, hid),
                                  title=f'{label} [{name}]')
    if err:
        flash(f"Could not open terminal: {err}", ok=False, secs=2)
    else:
        flash(f"Opened a new terminal running {label} as '{name}'", secs=1.8)
