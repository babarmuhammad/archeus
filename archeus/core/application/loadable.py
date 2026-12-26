"""What is installed for an account or a project, and whether the runs Archeus
starts load it (rows 33-35, Q469); and the switch for a project's MCP server.

Every file is read through `harnesses.sources`, the reader that decides what a
run loads. What leaves here is names and counts: never a command line, an
environment value, a header, a URL, a permission rule or a path.
"""

import hashlib
import os
from collections import Counter

from ...harnesses import sources
from ...infra import folders
from ...infra.db import rows
from ...node import isolation
from ..domain import entities, ids
from ..world import inspection
from ..redact import redact
from . import errors, lifecycle, optins

#: harnesses that load none of these
_OTHER_HARNESSES = ('codex', 'pi')
#: each settings source: where it is read from, and its name for a person
_SETTINGS = {'user': ('settings.json', 'this account’s settings'),
             'project': ('.claude/settings.json', 'this project’s shared settings'),
             'local': ('.claude/settings.local.json', 'this project’s local settings')}
_UNKNOWN = 'contents that are not known'
_THEIRS = {'user': 'this account’s settings', 'project': 'this project’s shared settings',
           'local': 'this project’s local settings'}


def _claude(account):
    return account.harness_id not in _OTHER_HARNESSES and account.node_id is None


def _home(account):
    # as the adapter resolves it: the recorded folder or none, never a default login
    return os.path.expanduser(account.home_ref) if account.home_ref else None


def _others(conn, kind):
    """What each owner of the other kind has switched on: a run has one account and
    one project, so these are what a run of this owner may load besides."""
    other = 'project' if kind == 'account' else 'account'
    cls = entities.Project if other == 'project' else entities.Account
    out = []
    for r in rows.listed(conn, cls):
        e = r.entity
        ids_ = {'account_id': None, 'project_id': None, other + '_id': e.id}
        opts = optins.effective(conn, **ids_)
        if not any(k in ('source', 'plugin', 'mcp') for _o, k, _n in opts):
            continue
        if other == 'account' and not _claude(e):
            continue
        out.append({'owner': other,
                    'label': '%s %s' % (other, e.label if other == 'account' else e.name),
                    'home': _home(e) if other == 'account' else None,
                    'root': None if other == 'account' else next(iter(e.root_paths), None),
                    'opts': opts, 'pins': optins.pins(conn, **ids_)})
    return out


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
         'rows': {(r.entity.kind, r.entity.name): (r.entity.id, r.entity.opted_in)
                  for r in rows.where(conn, entities.OptIn, **{kind + '_id': owner_id})},
         'others': _others(conn, kind),
         # an isolated run is a Claude Code one, and only where dispatch of them is on
         'isolated': isolation.production_dispatch_enabled() and (kind == 'project' or _claude(e))}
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
        f['accounts'] = 0
        return f
    f['root'] = e.root_paths[0] if e.root_paths else None
    f['notes'].append(
        'Read from the project folder. A run reads its own checkout of it, so a file that '
        'is not committed is not there.' if f['root'] else
        'This project records no folder, so nothing is read from it.')
    claude = [r.entity for r in rows.listed(conn, entities.Account) if _claude(r.entity)]
    f['accounts'] = len(claude)
    f['homes'] = [(a.label, _home(a)) for a in claude if a.home_ref]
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


def _merged(copies):
    """(hooks, MCP servers, skills, whether the copies differ) over every copy, also
    what was read of a copy with a broken file: the largest set any account would load."""
    sets = [(Counter(c['hooks']), Counter(c['mcp']), Counter(c['skills'])) for c in copies]
    hooks, mcp, skills = Counter(), Counter(), Counter()
    for h, m, s in sets:
        hooks, mcp, skills = hooks | h, mcp | m, skills | s
    return sum(hooks.values()), sum(mcp.values()), sorted(skills), any(s != sets[0] for s in sets)


def _loaded_by(other):
    """(plugin names, MCP server names) that *other*'s switches load."""
    inv = sources.take(other['home'], other['root'], other['opts'], pins=other['pins'],
                       bounded=False)['items']
    plugins = {n for _o, k, n in other['opts'] if k == 'plugin'}
    plugins |= {i['name'] for i in inv if i['type'] == 'plugin' and i['source'] in sources.SOURCES
                and i['status'] in sources.LOADED}
    if other['owner'] == 'account':
        plugins = {n for n in plugins if other['home'] and sources.plugin_dir(other['home'], n)}
    return plugins, {i['name'] for i in inv if i['type'] == 'mcp_server'
                     and i['source'] in ('user', 'project') and i['status'] in sources.LOADED}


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
    others = [(o['label'], _loaded_by(o)) for o in f['others']]
    items = []

    def who(which, name):
        return ', '.join(label for label, got in others if name in got[which])

    def add(kind, name, where, on, *, title=None, fixed=None, note=None, brings='', skills=(),
            confirm=None, digest=None, elsewhere=None, always=False):
        shown = _clean(name)[:sources.NAME_MAX]
        mine = (kind, name) in opted
        if not fixed and not mine and (
                shown != name or '..' in name or not entities._OPT_IN_NAME.fullmatch(name)):
            fixed = 'Its name cannot be saved as a switch.'
        # a name that cannot be shown as it is is switched off by its row's id, never on
        altered = mine and shown != name
        if altered:
            confirm = digest = None
        state = 'always on' if always else 'switched on here' if on else (
            'switched on here, but not loaded' if mine else 'not switched on here')
        counted = ('Archeus could not read what it brings.' if brings == _UNKNOWN else
                   'Counted: %s.' % (brings or 'nothing'))
        items.append({'kind': kind, 'name': shown, 'title': title or shown, 'from': where,
                      'on': on, 'state': state, 'opted_in': mine, 'fixed': fixed, 'note': note,
                      'brings': brings,
                      'skills': sorted({_clean(s)[:sources.NAME_MAX] for s in skills}),
                      # switching code on always asks: what a reader counts is not all
                      # that can run
                      'confirm': None if fixed or not confirm else
                      'Switch on %s for the runs Archeus starts? %s' % (confirm, (
                          'It is started for each run.' if kind == 'mcp' else
                          counted + ' Settings and plugins can run commands which Archeus '
                          'does not count.')),
                      'digest': digest, 'elsewhere': elsewhere,
                      'opt_in_id': f['rows'][kind, name][0] if altered else None})

    # plugins first: a settings row counts what its own plugins bring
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
    hooks_of = {}
    for name in sorted(names | set(installed)):
        mine = [i for i in inv if i['type'] == 'plugin' and i['name'] == name]
        by = [i['source'] for i in mine if i['source'] in sources.SOURCES
              and ('source', i['source']) in opted]
        managed = any(i['source'] == 'managed' for i in mine)
        copies = [sources.plugin_contents(h, name) for _l, h in installed.get(name, ())]
        for c in copies:
            unreadable += [('plugin %s: %s' % (_clean(name)[:sources.NAME_MAX], rel), err)
                           for rel, err in c['errors']]
        hooks, mcp, skills, differ = _merged(copies)
        hooks_of[name] = hooks
        known = any(not c['errors'] for c in copies)
        mine_opted = ('plugin', name) in opted
        # with no account registered, a project cannot tell what is installed
        found = name in installed or (owner == 'project' and not f['homes'])
        where = ['enabled in %s' % _THEIRS[i['source']] for i in mine
                 if i['source'] in sources.SOURCES]
        where += ['installed in this account' if label is None else 'installed in account %s'
                  % label for label, _h in installed.get(name, ())]
        fixed = None
        notes = []
        if managed:
            where = ['managed settings']
            said = 'Managed settings apply whatever Archeus says.'
            # an opt-in of it can still be removed
            if mine_opted:
                notes.append(said)
            else:
                fixed = said
        elif by and not mine_opted:
            fixed = 'Loaded with %s: switch those off to stop it.' % _THEIRS[by[0]]
        elif by:
            notes.append('Also loaded with %s, so switching this off does not stop it.'
                         % _THEIRS[by[0]])
        if not found and not managed:
            notes = ['Not installed, so no run loads it.']
            if not mine_opted:
                fixed = 'It is not installed.'
        if known and any(c['errors'] for c in copies):
            notes.append('An installed copy could not be read in full, so more may run.')
        if differ:
            notes.append('The installed copies differ; the largest set is shown.')
        have = [label for label, _h in installed.get(name, ())]
        if owner == 'project' and have and len(have) < f['accounts']:
            notes.append('%s run loads it only on %s: the other accounts do not have it.' % (
                'A' if mine_opted or by else 'When switched on, a',
                ', '.join('account %s' % a for a in sorted(set(have)))))
        also = who(0, name)
        add('plugin', name, ', '.join(where) or 'switched on by name',
            managed or bool(found and (mine_opted or by)), fixed=fixed, note=' '.join(notes) or None,
            brings=_words(_count(hooks, 'hook'), _count(mcp, 'MCP server', ' (never started)'),
                          _count(len(skills), 'skill')) if known else _UNKNOWN,
            skills=skills, confirm='the plugin %s' % name, always=managed,
            elsewhere='Also switched on for %s.' % also if also else None)

    plugins = items[:]
    del items[:]
    for src in entities.SOURCE_OWNERS[owner]:
        part = [i for i in inv if i['source'] == src]
        n = {t: sum(i['type'] == t for i in part) for t in ('hook', 'plugin', 'permission',
                                                            'claude_md')}
        skills = [i['name'] for i in part if i['type'] == 'skill']
        theirs = sum(hooks_of.get(i['name'], 0) for i in part if i['type'] == 'plugin')
        # as `sources.take`: an account without a folder has no settings to load
        nowhere = src == 'user' and not home
        mine = ('source', src) in opted
        add('source', src, _SETTINGS[src][0], mine and not nowhere, title=_SETTINGS[src][1],
            fixed='Archeus has no settings of this account to load, so there is nothing to switch on.'
            if nowhere and not mine else None,
            brings=_words(_count(n['hook'], 'hook'), _count(n['plugin'], 'plugin'),
                          _count(theirs, 'hook', ' from its plugins'),
                          _count(len(skills), 'skill'),
                          _count(n['permission'], 'permission rule'),
                          _count(n['claude_md'], 'CLAUDE.md file')),
            skills=skills, confirm=_SETTINGS[src][1])
    items += plugins

    for i in inv:
        if i['type'] != 'mcp_server' or i['source'] not in ('user', 'project'):
            continue
        name, gone = i['name'], i['status'] == 'not_found'
        note = 'It is not in the file any more.' if gone else (
            'The .mcp.json file changed since this was approved, so no run loads it. Switch it '
            'on again to approve the file as it is now.' if i.get('reason') == 'mcp_changed' else
            'Approved for no version of .mcp.json, so no run loads it. Switch it on again.'
            if i.get('reason') == 'mcp_not_pinned' else None)
        also = who(1, name)
        # one name, two definitions: a run is given the account's (sources.mcp_config)
        elsewhere = None if not also else (
            'A server of the same name is switched on for %s: %s' % (also, (
                'a run on that account uses the account’s server, not this one.'
                if owner == 'project' else
                'when both are switched on, a run uses this account’s server.')))
        add('mcp', name, 'this account’s .claude.json' if i['source'] == 'user' else '.mcp.json',
            i['status'] in sources.LOADED, note=note,
            brings='1 MCP server, started for each run',
            confirm='the MCP server %s' % name, elsewhere=elsewhere,
            digest=sha if owner == 'project' and not gone else None)

    for (kind, name), (_id, on) in sorted(f['rows'].items()):
        if kind in ('context', 'verify'):
            items.append({'kind': kind, 'name': name, 'title': name, 'from': 'added by Archeus',
                          'on': on, 'state': '%s here' % ('switched on' if on else
                                                          'not switched on'),
                          'opted_in': on, 'fixed': None, 'note': None, 'brings': '',
                          'skills': [], 'digest': None, 'elsewhere': None,
                          'confirm': None if on else
                          'Switch on %s for the runs Archeus starts?' % name,
                          'opt_in_id': None})

    for d in ([os.path.join(home, 'skills')] if home else []) + (
            [os.path.join(root, '.claude', 'skills')] if root else []):
        try:
            os.listdir(d)
        except FileNotFoundError:
            pass
        except OSError as e:
            unreadable.append(('skills', type(e).__name__))

    notes = f['notes'] + (['A run that is sealed off from this computer (isolated) starts no '
                           'MCP server and loads nothing from an account’s folder, whatever is '
                           'switched on here.'] if f['isolated'] else [])
    return {'owner': owner, 'owner_id': f['owner_id'], 'items': items, 'notes': notes,
            'unreadable': [{'file': n, 'error': e} for n, e in sorted(set(unreadable))]}


def _away(root):
    path = os.path.normpath(os.path.join(root, '.mcp.json'))
    return folders.unlookable(path) == folders.NETWORK


def network_root(conn, owner_id):
    """The project's first root when its `.mcp.json` must be read before the writer, or None."""
    row = rows.get(conn, entities.Project, owner_id) if ids.is_id(owner_id, 'project') else None
    root = next(iter(row.entity.root_paths), None) if row else None
    return root if root and _away(root) else None


def listing(f, here):
    """`available`, where a network folder is read only for a request from this computer
    (*here*) and then within the time limit: looking signs this computer in to the server."""
    mine = bool(f['root']) and _away(f['root'])
    away = [o for o in f['others'] if o['root'] and _away(o['root'])]
    if not (mine or away):
        return available(f)
    if here:
        try:
            return inspection.called(available, f)
        except TimeoutError:
            if mine:
                raise errors.Conflict('The folder of this project did not answer in time.',
                                      {}) from None
        why = 'did not answer in time'
    else:
        if mine:
            raise errors.Conflict('This project is on a network folder: its switches are listed '
                                  'on the computer running Archeus.', {})
        why = 'is read only on the computer running Archeus'
    note = 'A project on a network folder was left out of this list: its folder %s.' % why
    return available(dict(f, others=[o for o in f['others'] if o not in away],
                          notes=f['notes'] + [note]))


def switch(tx, *, actor, owner_id, kind, name, opted_in, shown_digest, expected_version=None,
           derived=None):
    """`optins.set_opt_in` for a project's MCP server, pinning the digest of the file
    the person was shown, and only while that is still the file."""
    if kind != 'mcp' or not ids.is_id(owner_id, 'project'):
        raise ValueError('only a project MCP opt-in pins a digest')
    if opted_in:
        root = next(iter(lifecycle.load(tx, entities.Project, owner_id).entity.root_paths), None)
        if root and _away(root):    # read before the writer, as [the root read, its digest]
            now = derived[1] if derived and derived[0] == root else False
        else:
            now = _sha(root)
        if now != shown_digest:
            raise errors.Conflict('The .mcp.json file changed after it was shown: look at the '
                                  'list again, then switch it on.', {})
    return optins.set_opt_in(tx, actor=actor, owner_id=owner_id, kind=kind, name=name,
                             opted_in=opted_in, expected_version=expected_version,
                             digest=shown_digest if opted_in else None)


def switch_off(tx, *, actor, owner_id, kind, opt_in_id, expected_version=None):
    """Switch off the row the list named by id: its stored name is one the list
    could not show as it is, so the client cannot send it back."""
    row = lifecycle.load(tx, entities.OptIn, opt_in_id)
    e = row.entity
    if (e.account_id or e.project_id) != owner_id or e.kind != kind:
        raise lifecycle.NotFound(opt_in_id)
    return optins.set_opt_in(tx, actor=actor, owner_id=owner_id, kind=kind, name=e.name,
                             opted_in=False, expected_version=expected_version)
