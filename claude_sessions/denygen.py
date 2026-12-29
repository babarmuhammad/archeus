"""Deny-rules generator — hard-block Claude from reading heavy/generated
content via permissions.deny in the PROJECT's .claude/settings.json.

A single stray Read of node_modules/ or a lockfile can burn thousands of
context tokens; permissions.deny enforces the block at the permission layer
(unlike .claudeignore, which is advisory). Only rules for things actually
present in the project are proposed, and the merge never clobbers existing
settings content.
"""

import json
import os
import sys

from . import config as _c
from . import health

HEAVY_DIRS =['node_modules', 'dist', 'build', 'out', '.venv', 'venv',
              '__pycache__', 'target', 'vendor', '.next', '.nuxt', 'coverage',
              '.tox', '.mypy_cache', '.pytest_cache', '.gradle', 'Pods']
LOCK_FILES = ['package-lock.json', 'yarn.lock', 'pnpm-lock.yaml', 'Cargo.lock',
              'poetry.lock', 'uv.lock', 'composer.lock', 'Gemfile.lock', 'go.sum']


def _case_insensitive_fs():
    # Windows and macOS (default) fold case in names; Linux does not
    return os.name == 'nt' or sys.platform == 'darwin'


def _entry_count(path):
    try:
        return len(os.listdir(path))
    except Exception:
        return 0


def scan_heavy(project_path, max_depth=2):
    """[(deny_pattern, why)] for heavy dirs / lock files actually present,
    scanning to `max_depth` levels below the project root (skips .git and
    doesn't descend into heavy dirs themselves)."""
    root = os.path.abspath(project_path) if project_path else ''
    if not root or not os.path.isdir(root):
        return []
    out = {}

    def _fold(name):
        return name.lower() if _case_insensitive_fs() else name

    # Windows folders are case-insensitive: Node_Modules is node_modules
    heavy = {_fold(d) for d in HEAVY_DIRS}
    locks = {_fold(f) for f in LOCK_FILES}

    def _rel(p):
        return os.path.relpath(p, root).replace(os.sep, '/')

    def _walk(path, depth):
        try:
            entries = list(os.scandir(path))
        except OSError:
            return
        for e in entries:
            if e.name == '.git':
                continue
            if e.is_dir(follow_symlinks=False):
                if _fold(e.name) in heavy:
                    rel = _rel(e.path)
                    pat = f'Read({rel}/**)'
                    if pat not in out:
                        out[pat] = f'{rel}/ present, {_entry_count(e.path)} entries'
                elif depth < max_depth:
                    _walk(e.path, depth + 1)
            elif e.is_file(follow_symlinks=False) and _fold(e.name) in locks:
                pat = f'Read(**/{e.name})'
                if pat not in out:
                    try:
                        kb = os.path.getsize(e.path) // 1024
                    except OSError:
                        kb = 0
                    out[pat] = f'{_rel(e.path)} present, {kb} KB'

    _walk(root, 0)
    return sorted(out.items())


def not_written_reason(project_path):
    """Why merge_deny wrote nothing, for the user: the cause first, then the file it names;
    a file that is not valid JSON is named as such, any other fault is the generic one.
    Call it under _c.SETTINGS_EDIT, in the same hold as merge_deny, so
    the file it reads is the one that was refused."""
    sp = os.path.join(os.path.abspath(project_path), '.claude', 'settings.json')
    why = health._refusal(project_path, sp)
    if why:
        return f'{why}: {sp} not read or written'
    try:
        with open(sp, encoding='utf-8-sig') as f:
            json.load(f)
    except FileNotFoundError:
        pass
    except ValueError as e:
        return f'not valid JSON ({e}): {sp}'
    except OSError:
        return f'{sp} could not be read'
    return 'not a plain JSON object with a deny list, or the write failed'


@_c.edits_settings
def merge_deny(project_path, patterns):
    """Merge deny patterns into <project>/.claude/settings.json →
    permissions.deny (create keys as needed, dedupe, preserve everything
    else). Returns (added, already_present), or None when the existing file
    is not a JSON object, its permissions.deny is not a list, the file is a
    link, outside the project, not regular or oversized (health._refusal), or
    the write failed: nothing is written then, so the user's content is never replaced."""
    if not project_path:
        return None
    sp = os.path.join(os.path.abspath(project_path), '.claude', 'settings.json')
    if health._refusal(project_path, sp):
        return None
    data = {}
    if os.path.exists(sp):
        try:
            with open(sp, encoding='utf-8-sig') as f:
                data = json.load(f)
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
    perms = data.setdefault('permissions', {})
    if not isinstance(perms, dict):
        return None
    deny = perms.setdefault('deny', [])
    if not isinstance(deny, list):
        return None
    added = existed = 0
    for pat in patterns:
        if pat in deny:
            existed += 1
        else:
            deny.append(pat)
            added += 1
    if added and not _c.write_json_atomic(sp, data):
        return None
    return added, existed


def deny_rules_screen(project_path, project_name):
    """Preview the proposed deny rules and write them on confirm."""
    from . import render
    from .config import C_DIM, C_RESET, C_OK, C_WARN
    from .ui import wait_event, flash, confirm
    found = scan_heavy(project_path)
    frame = [render.header('ARCHEUS', project_name, 'DENY RULES'), '',
             f"  {C_DIM}Block Claude from reading heavy/generated content "
             f"(.claude/settings.json → permissions.deny):{C_RESET}", '']
    if not found:
        frame += [f"  {C_OK}Nothing heavy found — no deny rules needed.{C_RESET}", '',
                  render.hint_keys([('ESC', 'back')])]
        render.render_frame(frame)
        while wait_event()[0] not in ('esc', 'enter'):
            pass
        return
    for pat, why in found:
        frame.append(f"  {C_WARN}{render.clean(pat)}{C_RESET}  {C_DIM}— {render.clean(why)}{C_RESET}")
    frame += ['', render.hint_keys([('ENTER', f'write {len(found)} rules'),
                                    ('ESC', 'cancel')])]
    render.render_frame(frame)
    while True:
        ev = wait_event()
        if ev[0] == 'esc':
            return
        if ev[0] == 'enter':
            break
    if not confirm(f"Write {len(found)} deny rules into this project's "
                   f".claude/settings.json?"):
        return
    with _c.SETTINGS_EDIT:
        merged = merge_deny(project_path, [p for p, _ in found])
        why = None if merged is not None else not_written_reason(project_path)
    if merged is None:
        flash(f"Not written, left unchanged: {why}", ok=False, secs=2.4)
        return
    added, existed = merged
    flash(f"Deny rules: {added} added, {existed} already present", ok=True, secs=1.8)
