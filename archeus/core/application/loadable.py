"""What is installed for an account or a project, and whether the runs Archeus
starts load it (rows 33-35, Q469); and the switch for a project's MCP server.

Every file is read through `harnesses.sources`, the reader that decides what a
run loads. What leaves here is names and counts: never a command line, an
environment value, a header, a URL, a permission rule or a path.
"""

import hashlib
import os

from ...harnesses import sources
from ...infra.db import rows
from ..domain import entities, ids
from ..redact import redact
from . import errors, lifecycle, optins

#: harnesses that load none of these
_OTHER_HARNESSES = ('codex', 'pi')
_SETTINGS = {'user': 'this account’s settings.json', 'project': '.claude/settings.json',
             'local': '.claude/settings.local.json'}


def _claude(account):
    return account.harness_id not in _OTHER_HARNESSES and account.node_id is None


def _home(account):
    # as the adapter resolves it: the recorded folder or none, never a default login
    return os.path.expanduser(account.home_ref) if account.home_ref else None


def facts(conn, owner_id):
    """What `available` needs from the database, so no file is read inside the read."""
    kind = next((k for k in ('account', 'project') if ids.is_id(owner_id, k)), None)
    cls = {'account': entities.Account, 'project': entities.Project}.get(kind)
    row = rows.get(conn, cls, owner_id) if cls else None
    if row is None:
        raise lifecycle.NotFound(owner_id)
    e, account = row.entity, owner_id if kind == 'account' else None
    project = None if account else owner_id
    f = {'owner': kind, 'owner_id': owner_id, 'home': None, 'root': None, 'notes': [],
         'opts': optins.effective(conn, account_id=account, project_id=project),
         'pins': optins.pins(conn, account_id=account, project_id=project),
         'additions': [(r.entity.kind, r.entity.name, r.entity.opted_in)
                       for r in rows.where(conn, entities.OptIn, **{kind + '_id': owner_id})
                       if r.entity.kind in ('context', 'verify')]}
    if kind == 'account':
        if not _claude(e):
            f['notes'].append('Only Claude Code on this computer loads these: nothing is read '
                              'for this account.')
        elif not e.home_ref:
            f['notes'].append('This account records no login folder, so Archeus reads nothing '
                              'from it, for this list or for a run.')
        else:
            f['home'] = _home(e)
        f['homes'] = [(None, f['home'])] if f['home'] else []
        return f
    f['root'] = e.root_paths[0] if e.root_paths else None
    f['notes'].append(
        'Read from the project folder. A run reads its own checkout of it, so a file that '
        'is not committed is not there.' if f['root'] else
        'This project records no folder, so nothing is read from it.')
    f['homes'] = [(r.entity.label, _home(r.entity)) for r in rows.listed(conn, entities.Account)
                  if _claude(r.entity) and r.entity.home_ref]
    return f


def _count(n, word, more=''):
    return '%d %s%s%s' % (n, word, '' if n == 1 else 's', more) if n else ''


def _words(*parts):
    return ', '.join(p for p in parts if p)


def _clean(name):
    return redact(''.join(c for c in name if c.isprintable()))


def _sha(root):
    data = sources._read(os.path.join(root, '.mcp.json'))[0] if root else None
    return hashlib.sha256(data).hexdigest() if data is not None else None


def available(f):
    """The list for one owner: `items`, what could not be read and notes."""
    owner, home, root = f['owner'], f['home'], f['root']
    opted = {(k, n) for _o, k, n in f['opts']}
    # read before the inventory: a file that changes in between leaves an old
    # digest, which the switch refuses
    sha = _sha(root)
    inv = sources.take(home, root, f['opts'], pins=f['pins'], bounded=False)['items']
    unreadable = [(i['name'], i.get('error')) for i in inv
                  if i['type'] in ('unreadable', 'managed_settings') and i.get('error')]
    items = []

    def add(kind, name, where, on, *, fixed=None, note=None, brings='', skills=(),
            confirm=None, digest=None):
        shown = _clean(name)
        if not fixed and (kind, name) not in opted and (
                shown != name or '..' in name or not entities._OPT_IN_NAME.fullmatch(name)):
            fixed = 'Its name cannot be recorded as an opt-in.'
        items.append({'kind': kind, 'name': shown, 'from': where, 'on': on,
                      'opted_in': (kind, name) in opted, 'fixed': fixed, 'note': note,
                      'brings': brings, 'skills': sorted({_clean(s) for s in skills}),
                      'confirm': None if fixed or not confirm else
                      'Switch on %s for the runs Archeus starts? It brings %s. That code then '
                      'runs on this computer.' % (confirm, brings or 'code that could not be read'),
                      'digest': digest})

    for src in entities.SOURCE_OWNERS[owner]:
        part = [i for i in inv if i['source'] == src]
        n = {t: sum(i['type'] == t for i in part) for t in ('hook', 'plugin', 'permission',
                                                            'claude_md')}
        skills = [i['name'] for i in part if i['type'] == 'skill']
        broken = any(i['type'] == 'unreadable' for i in part)
        add('source', src, _SETTINGS[src], ('source', src) in opted,
            brings=_words(_count(n['hook'], 'hook'), _count(n['plugin'], 'plugin'),
                          _count(len(skills), 'skill'),
                          _count(n['permission'], 'permission rule'),
                          _count(n['claude_md'], 'CLAUDE.md file')),
            skills=skills,
            confirm='the %s settings' % src if n['hook'] or n['plugin'] or broken else None)

    names = {i['name'] for i in inv if i['type'] == 'plugin' and i['source'] != 'cli'}
    names |= {n for k, n in opted if k == 'plugin'}
    installed = {}
    for label, h in f['homes']:
        got, err = sources.installed_plugins(h)
        if err:
            unreadable.append(('plugins/installed_plugins.json', err))
        for name in got:
            if sources.plugin_dir(h, name):
                installed.setdefault(name, []).append((label, h))
    for name in sorted(names | set(installed)):
        mine = [i for i in inv if i['type'] == 'plugin' and i['name'] == name]
        by = [i['source'] for i in mine if i['source'] in sources.SOURCES
              and ('source', i['source']) in opted]
        managed = any(i['source'] == 'managed' for i in mine)
        got = sources.plugin_contents(installed[name][0][1] if name in installed else None, name)
        unreadable += [('plugin %s: %s' % (_clean(name), rel), err) for rel, err in got['errors']]
        mine_opted = ('plugin', name) in opted
        # with no account registered, a project cannot tell what is installed
        found = name in installed or (owner == 'project' and not f['homes'])
        where = ['enabled in the %s settings' % i['source'] for i in mine
                 if i['source'] in sources.SOURCES]
        where += ['installed in this account' if label is None else 'installed in account %s'
                  % label for label, _h in installed.get(name, ())]
        fixed = note = None
        if managed:
            where, fixed = ['managed settings'], 'Managed settings apply whatever Archeus says.'
        elif by and not mine_opted:
            fixed = 'Loaded with the %s settings: switch those off to stop it.' % by[0]
        elif by:
            note = 'Also loaded with the %s settings, so switching this off does not stop it.' % by[0]
        if not found and not managed:
            note = 'Not installed, so no run loads it.'
            if not mine_opted:
                fixed = 'It is not installed.'
        brings = _words(_count(len(got['hooks']), 'hook'),
                        _count(len(got['mcp']), 'MCP server', ' (never started)'),
                        _count(len(got['skills']), 'skill'))
        add('plugin', name, ', '.join(where) or 'opted in by name',
            managed or bool(found and (mine_opted or by)), fixed=fixed, note=note,
            brings=brings, skills=got['skills'],
            confirm='the plugin %s' % name if got['hooks'] or got['mcp'] or got['errors'] else None)

    for i in inv:
        if i['type'] != 'mcp_server' or i['source'] not in ('user', 'project'):
            continue
        name, gone = i['name'], i['status'] == 'not_found'
        note = 'It is not in the file any more.' if gone else (
            'The .mcp.json file changed since this was approved, so no run loads it. Switch it '
            'on again to approve the file as it is now.' if i.get('reason') == 'mcp_changed' else
            'Approved for no version of .mcp.json, so no run loads it. Switch it on again.'
            if i.get('reason') == 'mcp_not_pinned' else None)
        add('mcp', name, 'this account’s .claude.json' if i['source'] == 'user' else '.mcp.json',
            i['status'] in sources.LOADED, note=note,
            brings='1 MCP server, started for each run',
            confirm='the MCP server %s' % name,
            digest=sha if owner == 'project' and not gone else None)

    for kind, name, on in f['additions']:
        items.append({'kind': kind, 'name': name, 'from': 'added by Archeus', 'on': on,
                      'opted_in': on, 'fixed': None, 'note': None, 'brings': '', 'skills': [],
                      'confirm': None, 'digest': None})

    for d in ([os.path.join(home, 'skills')] if home else []) + (
            [os.path.join(root, '.claude', 'skills')] if root else []):
        try:
            os.listdir(d)
        except FileNotFoundError:
            pass
        except OSError as e:
            unreadable.append(('skills', type(e).__name__))

    return {'owner': owner, 'owner_id': f['owner_id'], 'items': items, 'notes': f['notes'],
            'unreadable': [{'file': n, 'error': e} for n, e in sorted(set(unreadable))]}


def switch(tx, *, actor, owner_id, kind, name, opted_in, shown_digest, expected_version=None):
    """`optins.set_opt_in` for a project's MCP server, pinning the digest of the file
    the person was shown, and only while that is still the file."""
    if kind != 'mcp' or not ids.is_id(owner_id, 'project'):
        raise ValueError('only a project MCP opt-in pins a digest')
    if opted_in:
        root = next(iter(lifecycle.load(tx, entities.Project, owner_id).entity.root_paths), None)
        if _sha(root) != shown_digest:
            raise errors.Conflict('The .mcp.json file changed after it was shown: look at the '
                                  'list again, then switch it on.', {})
    return optins.set_opt_in(tx, actor=actor, owner_id=owner_id, kind=kind, name=name,
                             opted_in=opted_in, expected_version=expected_version,
                             digest=shown_digest if opted_in else None)
