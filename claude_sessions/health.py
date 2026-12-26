"""Project health — launcher-side auto-mitigations for the most frequent
Claude Code problems (2026 field research: token burn, context bloat,
CLAUDE.md over-budget, silent MCP failures, context loss after /compact,
permission fatigue, Windows path pitfalls).

All checks are fast and local. Surfaced as a card in the workspace screen and
as pre-launch warnings.
"""

import os
import re
import stat
import json
from collections import Counter

from archeus.core.redact import redact

from . import config as _c
from . import store
from .memory import tokens_estimate
from .render import clean

CLAUDEMD_TOKEN_WARN = 1500
BURN_WARN_PCT = 70
# a cloned project can commit anything under .claude/: settings_hygiene reads at most this
MAX_SETTINGS_BYTES = 1024 * 1024


# ── checks ───────────────────────────────────────────────────

def check_project(project_path, proj_folder):
    """[(severity 'warn'|'info', message, hint)] — cheap, no Claude calls."""
    out = []
    out += _check_claudemd(project_path)
    out += _check_memory(project_path, proj_folder)
    out += _check_dirs(proj_folder)
    out += _check_burn()
    out += _check_mcp()
    out += _check_settings_hygiene(project_path)
    return out


def _inside(project_path, p):
    # resolves the whole path: a symlinked or junctioned .claude points outside the project
    root = os.path.normcase(os.path.realpath(project_path))
    return os.path.normcase(os.path.realpath(p)).startswith(os.path.join(root, ''))


def _refusal(project_path, p):
    """Why the settings path p must not be read or written: '' when it is a plain file,
    or nothing at all, inside the project."""
    if os.path.islink(p):
        return 'a symlink'
    if not _inside(project_path, p):
        return 'outside the project'
    try:
        st = os.stat(p)
    except OSError:
        return ''                            # absent or un-stat-able: the read answers it
    if not stat.S_ISREG(st.st_mode):
        return 'not a regular file'          # a FIFO would block the read
    if st.st_size > MAX_SETTINGS_BYTES:
        return 'larger than %d bytes' % MAX_SETTINGS_BYTES
    return ''


def settings_hygiene(project_path):
    """[{'path', 'line', 'rule', 'sample'}]: what the shared redactor finds in this
    project's Claude Code settings files and in Archeus's own memory rule files (Claude
    Code's "Don't ask again" stores the whole command, inline password included), and
    which of those files git would commit (`line` 0). Report only, owner item 101:
    nothing here edits, untracks or gitignores a file."""
    from .memrules import RULE_PREFIX
    from .repos import _git
    if not project_path:
        return []

    rules = os.path.join(project_path, '.claude', 'rules')
    files = [os.path.join('.claude', n) for n in ('settings.json', 'settings.local.json')]
    if _inside(project_path, rules) and os.path.isdir(rules):
        try:
            files += [os.path.join('.claude', 'rules', n) for n in sorted(os.listdir(rules))
                      if n.startswith(RULE_PREFIX)]
        except OSError:
            pass
    out, present = [], []
    for rel in files:
        p = os.path.join(project_path, rel)
        if _refusal(project_path, p):
            continue                         # silent: pinned by T-3304 and fyq1327 (OWNER, fyq1458)
        try:
            with open(p, encoding='utf-8-sig', errors='replace') as f:
                text = f.read(MAX_SETTINGS_BYTES + 1)   # bounded even if it grew after the stat
        except OSError:
            continue
        present.append(rel)
        kind_of = {}
        if rel.endswith('.json'):
            try:
                for kind, items in (json.loads(text).get('permissions') or {}).items():
                    for r in items if isinstance(items, list) else ():
                        kind_of[json.dumps(r)] = 'permissions.' + kind
            except (ValueError, AttributeError):
                pass
        default = 'setting' if rel.endswith('.json') else 'memory rule'
        for i, line in enumerate(text.splitlines(), 1):
            masked = redact(line)
            if masked != line:
                out.append({'path': rel, 'line': i, 'rule': kind_of.get(line.strip().rstrip(','), default),
                            'sample': masked.strip()[:160]})
    exposed = {f['path'] for f in out} | {r for r in present if r.endswith('settings.local.json')}
    listed = _git(['ls-files', '-t', '-z', '--cached', '--others', '--exclude-standard', '--']
                  + [r.replace(os.sep, '/') for r in sorted(exposed)], project_path) if exposed else None
    for row in (listed or '').split('\0'):
        tag, _, rel = row.partition(' ')
        if os.path.normpath(rel) in exposed:
            out.append({'path': os.path.normpath(rel), 'line': 0,
                        'rule': 'not ignored by git' if tag == '?' else 'tracked by git', 'sample': ''})
    return out


def _check_settings_hygiene(project_path):
    try:
        found = settings_hygiene(project_path)
    except Exception:
        return []
    return [('warn', clean('%s:%d: a secret in %s: %s' % (f['path'], f['line'], f['rule'], f['sample'])),
             'take it out by hand and rotate it; Archeus never edits this file') if f['line'] else
            ('warn', clean('%s is %s' % (f['path'], f['rule'])),
             'gitignore it or `git rm --cached` it by hand; Archeus never changes it')
            for f in found]


def _check_claudemd(project_path):
    p = os.path.join(project_path or '', 'CLAUDE.md')
    if not os.path.isfile(p):
        return []
    try:
        raw = open(p, 'rb').read()
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            return [('warn', 'CLAUDE.md is not valid UTF-8',
                     'Claude may misread it — re-save as UTF-8')]
        tok = tokens_estimate(text)
        if tok > CLAUDEMD_TOKEN_WARN:
            return [('warn', f'CLAUDE.md is heavy (~{tok} tok, loads EVERY session)',
                     'trim prose; memory digest is already micro — check AUTOGEN/SESSIONS size')]
    except Exception:
        pass
    return []


def _check_memory(project_path, proj_folder):
    from . import memory as memory_mod
    mem = memory_mod.load_memory(project_path, proj_folder)
    if not mem.get('entities'):
        # the action, not the terminal's key path: this text is rendered in
        # the GUI's Project health card too, next to the button that does it
        return [('info', 'no semantic memory yet',
                 'build memory — Claude reads the project once and remembers it')]
    out = []
    if mem.get('pending_units'):
        # not an error any more: a cycle does what its budget allows and leaves
        # the rest queued, and with auto-memory on the next cycle takes them
        out.append(('info', f"{mem['pending_units']} module(s) still queued for memory",
                    'the next auto cycle takes them — or build memory to finish now'))
    try:
        from .workspace import load_manifest
        man = load_manifest(project_path, proj_folder) or {}
        base = (man.get('operations') or {}).get('memory') or {}
        if base:
            from .repos import _git
            head = (_git(['rev-parse', 'HEAD'], project_path) or '').strip()
            if head and base.get('head_at_gen') and head != base['head_at_gen']:
                out.append(('info', 'memory may be stale (repo HEAD moved since build)',
                            'rebuild memory to refresh — incremental, cheap'))
    except Exception:
        pass
    return out


def _check_dirs(proj_folder):
    from .sessions import load_add_dirs, load_extra_paths
    out = []
    try:
        for d in load_add_dirs(proj_folder) or []:
            if not os.path.isdir(d):
                out.append(('warn', clean(f'--add-dir path missing: {d}'), 'x to edit add-dirs'))
        for d in load_extra_paths(proj_folder) or []:
            if not os.path.isdir(d):
                out.append(('warn', clean(f'extra PATH missing: {d}'), 'p to edit paths'))
    except Exception:
        pass
    return out


def _check_burn():
    """Token-burn advisor: session window ≥70% → suggest cheaper launch opts."""
    try:
        from . import usage as usage_mod
        with usage_mod._lock:
            data = usage_mod._data
        if not data:
            return []
        for label, pct, _r in usage_mod._extract_windows(data):
            if label == 'session' and pct >= BURN_WARN_PCT:
                return [('warn', f'session window at {pct:.0f}%',
                         'consider model=sonnet / lower effort for routine work')]
    except Exception:
        pass
    return []


def _check_mcp():
    try:
        from . import mcp as mcp_mod
        getattr(mcp_mod, 'ensure_mcp_background', lambda: None)()
        err = getattr(mcp_mod, '_mcp_error', '')
        if getattr(mcp_mod, '_mcp_ready', False) and err:
            detail = '' if isinstance(err, bool) else ': ' + clean(redact(str(err)))
            return [('warn', 'MCP check failed' + detail,
                     'servers may fail silently in-session')]
    except Exception:
        pass
    return []


# ── context-loss insurance (session log) ─────────────────────

SESSION_LOG = os.path.join(store.WORKDIR, 'session-log.md')
_LOG_MAX_LINES = 400


def append_session_log(project_path, proj_folder, sid):
    """Append a 5-line summary of the finished session (goal + files touched)
    to .archeus/session-log.md — local, no Claude call. Next session can
    recall what happened even after /compact killed the context."""
    try:
        from .sessions import session_changed_files, get_session_info
        jsonl = store.transcript_path(proj_folder, sid)
        if not os.path.isfile(jsonl):
            return False
        preview, _cnt = get_session_info(jsonl)
        files = session_changed_files(jsonl)[:5]
        from datetime import datetime
        stamp = datetime.now().strftime('%Y-%m-%d %H:%M')
        lines = [f"## {stamp} — {sid[:8]}",
                 f"goal: {redact(preview or '?')[:160]}"]
        if files:
            lines.append("touched: " + ', '.join(p for p, _n in files))
        lines.append('')
        p = os.path.join(project_path, SESSION_LOG)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        from . import proc
        # the read and the rewrite sit under one lock, so a second session
        # finishing meanwhile cannot have its line dropped by our write
        with proc.file_lock(p + '.lock', wait=5.0):
            old = ''
            if os.path.isfile(p):
                old = open(p, encoding='utf-8', errors='ignore').read()
            new = old + '\n'.join(lines) + '\n'
            # keep the log bounded — drop oldest entries
            all_lines = new.splitlines()
            if len(all_lines) > _LOG_MAX_LINES:
                new = '\n'.join(all_lines[-_LOG_MAX_LINES:]) + '\n'
            if not _c.write_atomic(p, new):
                raise OSError(f'session log write failed: {p}')
            return True
    except Exception:
        _c.log.exception('health: session log failed')
        return False


# ── permission allowlist from history ────────────────────────

def frequent_bash_commands(proj_folder, min_count=3, top_k=10):
    """Most frequent first-word Bash commands across this project's
    transcripts → allowlist candidates [('git', 42), ...]."""
    counts = Counter()
    if not proj_folder or not os.path.isdir(proj_folder):
        return []
    from . import transcripts
    for nm in transcripts.session_files(proj_folder):
        for obj in transcripts.iter_json(os.path.join(proj_folder, nm),
                                         prefilter='"Bash"'):
            msg = obj.get('message')
            content = msg.get('content') if isinstance(msg, dict) else None
            for block in content if isinstance(content, list) else ():
                if (isinstance(block, dict) and block.get('type') == 'tool_use'
                        and block.get('name') == 'Bash'):
                    inp = block.get('input')
                    cmd = inp.get('command') if isinstance(inp, dict) else None
                    words = cmd.split() if isinstance(cmd, str) else []
                    word = words[0] if words else ''
                    # a token run as a command (`sk-...`) passes the character test;
                    # redact the case as typed, since AKIA-style keys match upper case only
                    if (word and re.fullmatch(r'[A-Za-z0-9_.-]+', word)
                            and redact(word) == word and redact(word.lower()) == word.lower()):
                        counts[word.lower()] += 1
    return [(w, c) for w, c in counts.most_common() if c >= min_count][:top_k]


# an allow rule for a shell or interpreter lets any code run unprompted, so it is never proposed
# the Windows suffix is part of the same command (`python.exe`), so it is matched too
_EXEC_FIRST_WORD = re.compile(
    r'(?:(ba|z)?sh|python[\d.]*|py|perl|ruby|node|curl|wget|ssh|sudo|doas|env|xargs|docker|npm|'
    r'powershell|pwsh|cmd|make|cmake|npx|pnpm|yarn|bun|deno|pip[\d.]*|pipx|uv|poetry|go|java|gcc|'
    r'cargo|bundle|gem|fish|ksh|mksh|csh|tcsh|dash|ash|xonsh|rc|pythonw|dotnet|osascript|cscript|wscript|mshta|'
    r'wsl|msiexec|rundll32|regsvr32|installutil|msbuild|lua|php|tclsh|wish|expect|irb)'
    r'(?:\.(?:exe|cmd|bat))?', re.I)


def propose_allowlist(project_path, proj_folder):
    """Diff-previewed permissions.allow additions to <project>/.claude/settings.json.
    Returns (n_added, err) — user approves via diffview before write."""
    cands = frequent_bash_commands(proj_folder)
    if not cands:
        return 0, 'no repeated Bash commands found in history'
    sp = os.path.join(project_path, '.claude', 'settings.json')
    cur, err = _read_settings(project_path, sp)
    if err:
        return 0, err
    allow = list((cur.get('permissions') or {}).get('allow') or [])
    new_rules = [f"Bash({w}:*)" for w, _c2 in cands
                 if f"Bash({w}:*)" not in allow and not _EXEC_FIRST_WORD.fullmatch(w)]
    if not new_rules:
        return 0, 'all frequent commands already allowed'
    old_text = json.dumps(cur, indent=2) if cur else ''
    new_text = json.dumps(_with_rules(cur, new_rules), indent=2)
    from . import diffview
    if not diffview.confirm(old_text, new_text, 'PERMISSIONS ALLOWLIST (project settings.json)'):
        return 0, 'rejected'
    # the file may have changed while the diff was open: add the rules to what is on disk now
    with _c.SETTINGS_EDIT:
        cur, err = _read_settings(project_path, sp)
        if err:
            return 0, err
        if not _c.write_atomic(sp, json.dumps(_with_rules(cur, new_rules), indent=2)):
            return 0, 'could not write %s' % sp
    return len(new_rules), ''


def _read_settings(project_path, sp):
    """(settings object, error). A missing file is an empty object; an unreadable one is
    not: approving a diff would replace the user's settings with only the new rules.
    A link, or a path outside the project, is refused and never followed (T-2717 F1)."""
    why = _refusal(project_path, sp)
    if why:
        return None, '%s is %s: not read or written' % (sp, why)
    if not os.path.isfile(sp):
        return {}, ''
    try:
        with open(sp, encoding='utf-8-sig') as f:
            cur = json.load(f)
    except (OSError, ValueError):
        return None, 'could not read %s' % sp
    if not isinstance(cur, dict) or not isinstance(cur.get('permissions') or {}, dict) \
            or not isinstance((cur.get('permissions') or {}).get('allow') or [], list):
        return None, '%s is not a settings object' % sp
    return cur, ''


def _with_rules(cur, rules):
    perms = cur.get('permissions') or {}
    allow = list(perms.get('allow') or [])
    return {**cur, 'permissions': {**perms, 'allow': allow + [r for r in rules if r not in allow]}}
