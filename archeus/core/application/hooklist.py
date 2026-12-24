"""Row 37, list only: the Claude Code hooks of an account or a project, as its
files hold them now. Read through `harnesses.sources`; nothing is run, looked up
or resolved, and nothing is written."""

import os
from collections import Counter

from claude_sessions.config import EVENT_WHEN

from ...harnesses import sources
from ..homes import scrub_shape, scrub_text
from ..redact import redact
from .loadable import _SETTINGS

MAX_HOOKS = 200
MAX_UNREADABLE = 50
TEXT_MAX = sources.NAME_MAX
COMMAND_MAX = 500

_NOTES = (
    'These are Claude Code’s hooks, as its files say now; Codex and pi hooks are not listed. '
    'Nothing is run or checked here.',
    'A run Archeus starts loads hooks only from the settings and plugins you switched on and '
    'from this computer’s managed settings, and adds Archeus’s own policy hook before each '
    'tool and before the context is compacted.',
)
_PARKED = 'Kept switched off by the old Archeus app: Claude Code does not read it.'
_MANAGED_WORDS = 'this computer’s managed settings'


def _safe(value, homes, limit):
    """(text, whether it was cut). Masked, made printable, masked again (dropping a
    character can join a token up), homes out, and only then cut."""
    text = ''.join(' ' if c.isspace() else c for c in redact(value)
                   if c.isspace() or c.isprintable())
    text = scrub_shape(scrub_text(redact(text), homes))
    return text[:limit], len(text) > limit


def _rows(doc, off=None, key='hooks'):
    """([(event, matcher, type, command, timeout, off)], entries skipped)."""
    out, skipped = [], 0
    for event, matcher, hook in sources.hook_entries(doc, key):
        type_ = hook.get('type', 'command') if hook is not None else None
        command = hook.get('command') if type_ == 'command' else None
        if not isinstance(type_, str) or not type_ or (
                type_ == 'command' and not (isinstance(command, str) and command)):
            skipped += 1
            continue
        t = hook.get('timeout')
        t = t if type(t) in (int, float) and 0 <= t <= 10 ** 9 else None
        out.append((event, matcher if isinstance(matcher, str) else '', type_, command, t, off))
    return out, skipped


def _plugins(f, docs):
    """[(row, source words)], entries skipped, what could not be read."""
    enabled = {}
    for doc in docs:
        got = doc.get('enabledPlugins')
        enabled.update(got if isinstance(got, dict) else {})
    by_name = {n for _o, k, n in f['opts'] if k == 'plugin'}
    installed, unreadable = {}, []
    for label, home in f['homes']:
        got, err = sources.installed_plugins(home)
        if err:
            unreadable.append(('plugins/installed_plugins.json', err))
        for name in got:
            if sources.plugin_dir(home, name):
                installed.setdefault(name, []).append((label, home))
    project = f['owner'] == 'project'
    # a project lists what its own settings name; what an account has is under the account
    names = set(enabled) | by_name | (set() if project else set(installed))
    out, skipped = [], 0
    for name in sorted(names):
        if name not in installed:
            if enabled.get(name) or name in by_name:
                unreadable.append(('plugin ' + name, 'not installed where Archeus looks, so its '
                                                      'hooks are not known'))
            continue
        off = None
        if not enabled.get(name):
            off = 'The plugin is not enabled in this %s’s settings.' % f['owner']
            if name in by_name:
                off += ' It is switched on by name for the runs Archeus starts.'
        found, labels, bad = Counter(), {}, 0
        for label, home in installed[name]:
            got = sources.plugin_contents(home, name)
            unreadable += [('plugin %s: %s' % (name, rel), err) for rel, err in got['errors']
                           if rel != '.mcp.json']
            if isinstance(got['manifest'].get('hooks'), (str, list)):
                unreadable.append(('plugin ' + name, 'its manifest names hook files, which '
                                                      'Archeus does not read'))
            rows, n = Counter(), 0
            for doc in got['hook_docs']:
                more, missed = _rows(doc, off)
                rows.update(more)
                n += missed
            found |= rows
            bad = max(bad, n)
            for row in rows:
                labels.setdefault(row, []).append(label)
        skipped += bad
        for row, count in found.items():
            where = 'plugin ' + name
            if project:
                where += ', installed in ' + ', '.join(
                    'account %s' % a for a in sorted(set(labels[row])))
            out += [(row, 'plugin', where)] * count
    return out, skipped, unreadable


def listing(f, homes):
    """The list for one owner, *f* as `loadable.facts` gives it."""
    project = f['owner'] == 'project'
    base = f['root'] if project else f['home']
    found, skipped, unreadable, notes, docs = [], 0, [], list(f['notes']), []
    read = bool(base) and os.path.isdir(base)
    if base and not read:
        unreadable.append(('the project folder' if project else 'the login folder', 'not found'))

    def take(path, source, words, label):
        nonlocal skipped
        doc, err = sources._json(path)
        if err:
            unreadable.append((label, err))
        doc = doc or {}
        if doc.get('disableAllHooks') is True:
            notes.append('%s set disableAllHooks, so Claude Code may run none of the hooks '
                         'below, whatever each one says.' % (words[:1].upper() + words[1:]))
        for off, key in ((None, 'hooks'), (_PARKED, 'hooks_disabled')):
            rows, n = _rows(doc, off, key)
            found.extend((row, source, words) for row in rows)
            skipped += n
        return doc

    # managed first: the cut must never be what hides them
    if project or base:
        take(sources.managed_path() if sources.MANAGED is None else sources.MANAGED,
             'managed', _MANAGED_WORDS, _MANAGED_WORDS)
    for src in (('project', 'local') if project else ('user',)) if base else ():
        rel, words = _SETTINGS[src]
        docs.append(take(os.path.join(base, rel), 'account' if src == 'user' else src, words,
                         '%s (%s)' % (words, rel.rsplit('/', 1)[-1])))
    if base:
        more, n, bad = _plugins(f, docs)
        found += more
        skipped += n
        unreadable += bad
    if project:
        notes.append('Hooks from an account’s own settings and plugins are listed under that '
                     'account.')

    def text(value, limit=TEXT_MAX):
        return _safe(value, homes, limit)[0]

    if any(row[2] != 'command' for row, _source, _words in found):
        notes.append('The count of hooks above counts only those that run a command.')
    hooks = []
    for (event, matcher, type_, command, timeout, off), source, words in found[:MAX_HOOKS]:
        shown, cut = (None, False) if command is None else _safe(command, homes, COMMAND_MAX)
        hooks.append({'event': text(event), 'when': text(EVENT_WHEN.get(event, event)),
                      'matcher': text(matcher), 'type': text(type_), 'command': shown, 'cut': cut,
                      'timeout': timeout, 'source': source, 'from': text(words),
                      'on': off is None, 'off': off})
    bad = sorted({(text(a), b) for a, b in unreadable})
    if len(bad) > MAX_UNREADABLE:
        notes.append('%d more files that could not be read are not named.'
                     % (len(bad) - MAX_UNREADABLE))
    return {'owner': f['owner'], 'owner_id': f['owner_id'], 'hooks': hooks,
            'notes': [*(text(n, 600) for n in notes), *_NOTES],
            'unreadable': [{'file': a, 'error': b} for a, b in bad[:MAX_UNREADABLE]],
            'skipped': skipped, 'more': max(0, len(found) - MAX_HOOKS), 'read': read}
