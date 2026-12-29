"""The committed head of one worktree merged into the branch of the repository's main worktree
(inventory row 47, last piece). This writes into a person's own checkout, so it is refused
wherever Core's guarded git, which reads no setting but the repository's own, would not write
what the person's git writes. Nothing is pushed, committed for them or removed."""

import contextvars
import logging
import os
import re
import stat
import threading
import time

from ...infra import folders, paths
from ..application import errors, lifecycle
from ..domain import entities, states
from ..domain.events import new_event
from ..domain.values import Ref
from ..sessions.service import _shown_path
from . import worktrees

log = logging.getLogger('archeus.core')

MERGED = 'repository.merged'
FILES_SHOWN = 20
#: what an unfinished operation leaves in the git directory
OPEN = ('MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD', 'BISECT_LOG', 'rebase-merge',
        'rebase-apply', 'sequencer', 'index.lock')
#: the attributes that change the bytes written; Core's git applies none of them
ATTRIBUTES = ('filter', 'working-tree-encoding', 'ident', 'eol', 'text', 'crlf')
UNCONFIRMED = ('Outcome not confirmed: git did not finish the merge as asked. Look at the '
               'repository (git status, git log) before doing anything else.')
MESSAGE = 'archeus: merge branch '
#: Windows' limits without core.longpaths: a file's path, and a folder's
MAX_PATH, MAX_DIR = 260, 248
UNSAFE_NAME = ('A file in that branch has a name Windows cannot safely hold (it would leave the '
               'folder, or Windows or git keeps it for itself): merge in a terminal.')

_busy, _lock = set(), threading.Lock()
#: seconds a preview has (the terminal reads with a 10 s limit); a merge has no limit of its own
SECONDS = 8
_BY = contextvars.ContextVar('merge_preview_by', default=None)
#: the person's line-ending settings, for the git calls of one request
_PINS = contextvars.ContextVar('merge_pins', default=())
#: (worktree, the ask of a session on it, what to call it): one git process a question
_ASK = contextvars.ContextVar('merge_ask', default=None)
UNSAFE_INDEX = ('A file the main worktree has on record has a name Windows cannot safely hold '
                '(it would leave the folder, or Windows or git keeps it for itself): merge in a '
                'terminal.')


INSIDE = ('There is a repository inside a worktree (a submodule or a nested clone): merge it '
          'in a terminal.')


class _Refused(Exception):
    pass


ON_NETWORK = ('This project is on a network folder, where Archeus does not merge. '
              'Merge in a terminal.')


def _not_on_network(path):
    """Before any look at the repository, and before git."""
    if folders.unlookable(os.path.normpath(path)) == folders.NETWORK:
        raise _Refused(ON_NETWORK)


def _open_missions(conn):
    from ...infra.db import rows
    return [r.entity.id for state in states.states('mission')
            if state not in states.terminal('mission')
            for r in rows.where(conn, entities.Mission, state=state)]


def recorded(conn, repo_id):
    """(folder, live executions, unfinished missions, project folders) from Core's records."""
    path, executions, _sessions = worktrees.recorded(conn, repo_id)
    from ...infra.db import rows
    repo = rows.get(conn, entities.Repository, repo_id).entity
    project = rows.get(conn, entities.Project, repo.project_id).entity
    return path, executions, _open_missions(conn), tuple(project.root_paths)


def _run(path, *args, stdin=None, timeout=60, merging=None):
    from ...node.local import LocalNode         # local: top-level loads subprocess
    return LocalNode.project_git(path, [*_PINS.get(), *args], stdin, _BY.get(), timeout,
                                 merging)


def _no_way_out(path, tree):
    """Refused at the first look, not at the press: the folders the merge's own git calls
    would follow out of the project, the ignored ones that stand where *tree* is written
    included."""
    r = _run(path, 'ls-files', '--others', '--exclude-standard', '--directory', '-z',
             merging=tree)
    if getattr(r, 'refused', False):
        raise _Refused(r.stderr)
    if r is None or r.returncode:
        raise _Refused('Git could not read the repository.')


def _git(path, *args, stdin=None, codes=(0,)):
    session = _ASK.get()
    # hash-object reads working files, so it gets the whole guarded call
    if session and session[0] == path and 'hash-object' not in args:
        try:
            got = session[1]([*_PINS.get(), *args], text=stdin, codes=codes)
        except Exception:               # out of time, or the configuration cannot be held
            log.exception('a git question about a worktree was not answered')
            got = None
        if got is None:
            raise _unreadable(*session[2])
        return got[0].decode('utf-8', 'replace')
    r = _run(path, *args, stdin=stdin)
    if r is None or r.returncode not in codes:
        raise _Refused('Git could not read the repository.')
    return r.stdout


def _in_session(t, what, body):
    """*body*'s result, its git questions about worktree *t* asked in one session."""
    from ...node.local import LocalNode

    def run(ask):
        token = _ASK.set((t['path'], ask, (t['record'], what)))
        try:
            return True, body()
        except Exception as e:              # the node would log it and answer None
            return False, e
        finally:
            _ASK.reset(token)
    got = LocalNode.tree_session(t['path'], run, timeout=60, deadline=_BY.get(),
                                 expect=(t['record'], t['common']))
    if got is None:
        raise _unreadable(t['record'], what)
    if not got[0]:
        raise got[1]
    return got[1]


def _names(out):
    return [n for n in out.split('\0') if n]


def _head(path):
    """(branch or '', commit or '') of the checkout at *path*."""
    ref = _git(path, 'symbolic-ref', '-q', 'HEAD', codes=(0, 1)).strip()
    # the full name: a tag named like the branch makes the short one `heads/<name>`
    return (ref[len('refs/heads/'):] if ref.startswith('refs/heads/') else '',
            _git(path, 'rev-parse', '-q', '--verify', 'HEAD', codes=(0, 1)).strip())


def _listed(path):
    """Every entry of the index as (mode, id, name, what the index remembers of the file),
    each name judged before anything looks at it."""
    out = _git(path, 'ls-files', '-s', '-z', '--debug').encode('utf-8', 'replace')
    at, entries = 0, []
    while at < len(out):
        head = worktrees._ENTRY.match(out, at)
        info = head and worktrees._STAT.match(out, head.end())
        if not info:
            raise _Refused('Git could not read the repository.')
        at = info.end()
        meta = (int(info[1]) * 10 ** 9 + int(info[2]), int(info[3]), int(info[4], 16))
        entries.append((head[1].decode(), head[2].decode(), head[4].decode('utf-8', 'replace'),
                        meta))
    # whoever can write the git folder can write any name into the index
    if any(_unsafe(e[2]) for e in entries):
        raise _Refused(UNSAFE_INDEX)
    return entries


def _filled(path, entries):
    return any(mode == '160000' and os.path.lexists(os.path.join(path, name, '.git'))
               for mode, _, name, _ in entries)


def _changed(path, gitdir, full):
    """(the tracked files that differ from HEAD, those of them that differ in line endings
    only, every tracked name). Without *full*, a file whose size and time are what the index
    remembers is taken as it is; that would hide a checkout Core's git reads otherwise than
    the person's, so the press reads every file."""
    entries = _listed(path)
    if _filled(path, entries):
        raise _Refused(INSIDE)
    try:
        written = 0 if full else os.lstat(os.path.join(gitdir, 'index')).st_mtime_ns
    except OSError:
        written = 0
    files = [(oid, name, meta) for mode, oid, name, meta in entries
             if mode in ('100644', '100755')]
    changed = set(_names(_git(path, 'diff', '--cached', '--name-only', '--no-renames',
                              '--no-ext-diff', '--ignore-submodules=dirty', '-z', 'HEAD', '--')))
    # git would read through a junction, wherever it leads
    for folder in {n.rsplit('/', k)[0] for _, n, _ in files for k in range(1, n.count('/') + 1)}:
        try:
            st = os.lstat(os.path.join(path, folder))
        except OSError:
            continue
        if worktrees._is_link(st):
            raise _Refused('A folder inside the main worktree is a link or junction: merge '
                           'in a terminal.')
    there = []
    for oid, name, meta in files:
        at = os.path.join(path, name)
        try:
            st = os.lstat(at)
        except OSError:
            st = None
        if st is None or not stat.S_ISREG(st.st_mode) and not os.path.isfile(at):
            changed.add(name)
        elif not (written and worktrees._unchanged(st, meta, written)):
            there.append((oid, name))
    got = _git(path, 'hash-object', '--stdin-paths',
               stdin=''.join(n + '\n' for _, n in there)).split() if there else []
    if len(got) != len(there):
        raise _Refused('Git could not read the repository.')
    endings = set()
    for (oid, name), now in zip(there, got):
        if oid == now:
            continue
        try:
            with open(os.path.join(path, name), 'rb') as f:
                data = f.read()
        except OSError:
            data = None
        # a file committed with CRLF is as committed, whatever autocrlf would make of it
        if data is not None and worktrees._blob(data, oid) == oid:
            continue
        changed.add(name)
        if data is not None and worktrees._only_endings(data, oid):
            endings.add(name)
    return changed, endings, {e[2] for e in entries}


def _foreseen(path, into_head, head):
    """(the tree the merge would make, the files that would conflict). No file, ref or index
    changes; git does add the merged objects to its store."""
    out = _git(path, '-c', 'merge.directoryRenames=false', 'merge-tree', '--write-tree',
               '--name-only', '--no-messages', '-z', into_head, head, codes=(0, 1))
    tree, *conflicts = _names(out)
    return tree, list(dict.fromkeys(conflicts))


def _as_windows(name):
    """*name* as Windows compares it: upper case one character at a time (ß stays ß)."""
    return ''.join(c.upper() if len(c.upper()) == 1 else c for c in name)


def _unsafe(name):
    return '\ufffd' in name or any(paths.refused_component(p) for p in name.split('/'))


def _in_the_way(path, written, names):
    """The first of the paths the merge writes where a file that is not git's stands, or a
    link leads elsewhere: git overwrites an ignored file without a word."""
    tracked = {_as_windows(n) for n in names}
    for letter, name in written:
        parts = name.split('/')
        for n in range(1, len(parts) + 1):
            part = '/'.join(parts[:n])
            try:
                st = os.lstat(os.path.join(path, part))
            except (FileNotFoundError, NotADirectoryError):
                break
            if worktrees._is_link(st):
                return part
            if _as_windows(part) in tracked:
                continue
            if n < len(parts) and os.path.isdir(os.path.join(path, part)):
                continue
            if letter == 'A' or n < len(parts):
                return part
    return None


def _attributes(path, source, names, *attributes):
    got = _git(path, 'check-attr', '--source=' + source, '-z', '--stdin', *attributes,
               stdin=''.join(n + '\0' for n in names)).split('\0')
    return zip(got[::3], got[1::3], got[2::3])


def _binary(path, tree, name):
    return '\0' in _git(path, 'cat-file', 'blob', '%s:%s' % (tree, name))


def _would_write_otherwise(path, tree, names, settings):
    """(attribute, file) for the first file the merge writes whose bytes a setting changes."""
    if not names:
        return None
    autocrlf = settings.get('core.autocrlf', 'false').lower()
    crlf = autocrlf in ('true', 'yes', 'on', '1')
    # what a text file gets on Windows when autocrlf does not decide
    native = not crlf and autocrlf != 'input' \
        and settings.get('core.eol', '').lower() in ('', 'native', 'crlf')
    found = list(_attributes(path, tree, names, *ATTRIBUTES))
    eols = {name for name, attribute, value in found
            if attribute == 'eol' and value != 'unspecified'}
    for name, attribute, value in found:
        if value == 'unspecified':
            continue
        if attribute in ('filter', 'working-tree-encoding', 'ident') and value != 'unset' \
                or attribute == 'eol' and value == ('lf' if crlf else 'crlf'):
            return attribute, name
        if attribute in ('text', 'crlf') and (
                value == 'unset' and crlf or value == 'input' and crlf
                or value in ('set', 'auto') and native and name not in eols) \
                and not _binary(path, tree, name):
            return attribute, name
    return None


def _sets_how(text):
    """Whether the attributes *text* has a rule that changes what is written or merged."""
    return any(not line.lstrip().startswith('#') and any(
        w.lstrip('-!').split('=')[0] in ATTRIBUTES + ('merge', 'binary')
        for w in line.split()[1:]) for line in text.splitlines())


def _rules_in(folder, value):
    """`_sets_how` of the attributes file *value*, and true of one that cannot be read."""
    from ...node.local import LocalNode
    text = LocalNode.attributes_text(folder, value)
    return text is None or _sets_how(text)


def _untracked_rules(path, written, names):
    """The first attributes file git does not track, in or above a folder the merge writes
    into, with such rules. Only those folders are looked at."""
    tracked = {_as_windows(n) for n in names}
    folders = {''}
    for letter, name in written:
        if letter != 'D':
            parts = name.split('/')[:-1]
            folders.update('/'.join(parts[:k]) + '/' for k in range(1, len(parts) + 1))
    for folder in sorted(folders):
        name = folder + '.gitattributes'
        # by its full path: `~` and `%` at the start of a setting's value mean something else
        if _as_windows(name) not in tracked and _rules_in(path, os.path.join(path, name)):
            return name
    return None


def _own_settings(path):
    """Ask the person's git for what Core's git does not read: their line endings are
    passed on to this request's calls where the repository sets none, and attributes of
    theirs that change what is written or merged refuse it. The settings in force, by
    key."""
    from ...node.local import LocalNode
    got = LocalNode.person_git_settings(path)
    if got is None:
        raise _Refused('Your own git settings could not be read: merge in a terminal.')
    values, files, conditional = got
    if conditional:
        raise _Refused('Your git settings have a conditional include (includeIf) whose file '
                       'sets line endings or an attributes file, takes in another file, or '
                       'cannot be read. Archeus cannot tell whether it applies here: merge in '
                       'a terminal.')
    if any(_sets_how(text) for text in files):
        raise _Refused('One of your own git attributes files (global or system) sets how files '
                       'are written or merged. Archeus does not apply it: merge in a terminal.')
    repo, named = {}, ''
    # with the scope: Core's own pins are in the list too, and would hide the repository's
    listed = _names(_git(path, 'config', '-z', '--show-scope', '--list'))
    for scope, entry in zip(listed[::2], listed[1::2]):
        key, sep, value = entry.partition('\n')
        repo[key] = value if sep else 'true'
        if key == 'core.attributesfile' and scope != 'command':
            named = value
    if _rules_in(path, named):
        raise _Refused('This repository\'s core.attributesFile names a file that sets how files '
                       'are written or merged, or cannot be read. Archeus does not apply it: '
                       'merge in a terminal.')
    pins = []
    for key in ('core.autocrlf', 'core.eol'):
        if key in values and key not in repo:
            if not re.fullmatch('[A-Za-z0-9]*', values[key]):
                raise _Refused('Your own %s setting could not be read.' % key)
            pins += ['-c', '%s=%s' % (key, values[key])]
            repo[key] = values[key]
    _PINS.set(tuple(pins))
    return repo


def _unreadable(record, what):
    """What git could not read, with the one cause known to look like something else."""
    try:
        common = os.path.join(record, 'commondir')
        if os.path.isfile(common):
            with open(common, 'rb') as f:
                common = os.path.join(record, f.read().decode().strip())
        else:
            common = record
        with open(os.path.join(common, 'config'), 'rb') as f:
            on = b'worktreeconfig' in f.read().lower()
    except OSError:
        on = False
    hint = ' (this repository has extensions.worktreeConfig on, and there is no ' \
        'config.worktree file for it; create an empty one, or merge in a terminal)' \
        if on and not os.path.isfile(os.path.join(record, 'config.worktree')) else ''
    return _Refused('Git could not read %s%s.' % (what, hint))


def _inside(folder, root):
    folder, root = (_as_windows(os.path.realpath(p)) for p in (folder, root))
    return folder == root or folder.startswith(root.rstrip(os.sep) + os.sep)


def _pick(path, tree_id_, repo_id):
    """The main worktree and the one *tree_id_* names, both readable."""
    status, trees, _cut = worktrees.records(path)
    if status != 'ok' or not trees:
        raise _Refused('Git\u2019s records of this repository cannot be read.')
    main = trees[0]
    source = next((t for t in trees if worktrees.tree_id(repo_id, t['path']) == tree_id_), None)
    if source is None:
        raise _Refused('That worktree is no longer listed. Read the list again.')
    if source is main:
        raise _Refused('That is the main worktree itself: choose another one.')
    if main['state'] == 'bare':
        raise _Refused('The repository is bare: it has no checkout to merge into.')
    if main['state'] != 'ok':
        raise _Refused('The main worktree cannot be read.')
    if source['state'] != 'ok':
        raise _Refused('That worktree cannot be read.')
    return trees, main, source


def _none_open(gitdir):
    for mark in OPEN:
        if os.path.lexists(os.path.join(gitdir, mark)):
            raise _Refused('The main worktree has an unfinished git operation (%s). Finish or '
                           'abort it first.' % mark)


def _in_use(trees, main, source, branches, executions, missions):
    worktrees.place(trees, 'executions', executions)
    if main['executions'] or source['executions']:
        return True
    home = os.path.normcase(os.path.join(paths.archeus_home(), 'worktrees'))
    for mission in missions:
        ulid = mission.split('_', 1)[-1]
        for tree, branch in zip((main, source), branches):
            folder = os.path.normcase(os.path.normpath(tree['path']))
            if branch == 'archeus/' + mission or branch.startswith('archeus/%s.' % mission) \
                    or folder.startswith(home + os.sep) and any(
                        os.path.normcase(x) in folder.split(os.sep) for x in (mission, ulid)):
                return True
    return False


def _looked(repo_id, path, tree_id_, executions, missions, roots, shown, full):
    """Everything the confirmation names and the merge needs; _Refused says why there is
    none."""
    if not worktrees.WINDOWS:
        raise _Refused('Archeus merges worktrees on Windows only for now.')
    trees, main, source = _pick(path, tree_id_, repo_id)
    # each HEAD's text, as records() read it, and one question for both commits
    into, branch = main['branch'], source['branch']
    # a network root is not resolved: its server may not answer
    if not any(_inside(main['path'], r) for r in roots
               if not folders.unlookable(os.path.normpath(r))):
        raise _Refused('The main worktree, %s, is not inside one of this project\u2019s folders. '
                       'Add that folder to the project first, then merge.' % shown(main['path']))
    if not into:
        raise _Refused('The main worktree is not on a branch (detached HEAD).')
    return _in_session(main, 'the main worktree', lambda: _judged(
        trees, main, source, into, branch, executions, missions, shown, full))


def _judged(trees, main, source, into, branch, executions, missions, shown, full):
    refs = dict(line.split(' ', 1)[::-1] for line in _git(
        main['path'], 'for-each-ref', '--format=%(objectname) %(refname)',
        'refs/heads/' + into, 'refs/heads/' + (branch or into)).splitlines())
    into_head, head = (refs.get('refs/heads/' + b, '') for b in (into, branch))
    if not into_head:
        raise _Refused('The main worktree has no commit yet.')
    if '=' in into:
        raise _Refused('The target branch has \u201c=\u201d in its name: merge it in a terminal.')
    if not head or not branch:
        raise _Refused('That worktree is not on a branch with a commit: merge it in a terminal.')
    _none_open(main['record'])
    if _in_use(trees, main, source, (into, branch), executions, missions):
        raise _Refused('One of the two worktrees is in use by a running execution or a mission '
                       'that has not ended. Its own checks decide that merge.')
    # before Core looks for a repository at a name its author chose
    there = [(e[:6], None, e.partition('\t')[2], None) for e in _in_session(
        source, 'that worktree',
        lambda: _names(_git(source['path'], 'ls-files', '-s', '-z')))]
    if any(mode == '160000' and _unsafe(name) for mode, _, name, _ in there):
        raise _Refused(UNSAFE_NAME)
    if _filled(source['path'], there):
        raise _Refused(INSIDE)
    settings = _own_settings(main['path'])
    changed, endings, names = _changed(main['path'], main['record'], full)
    if changed:
        if changed == endings:
            raise _Refused(
                'The files here have other line endings than your git settings give. A '
                '.gitattributes file can set them, and Archeus does not apply it: merge in a '
                'terminal.')
        raise _Refused('The main worktree has uncommitted changes to tracked files (or files a '
                       'filter or line-ending setting rewrites, which Archeus does not run). '
                       'Commit or stash them, or merge in a terminal.')
    base = _git(main['path'], 'merge-base', head, into_head, codes=(0, 1)).strip()
    if not base:
        raise _Refused('The two branches have no commit in common: merge them in a terminal.')
    if base == head:
        raise _Refused('Nothing to merge: %s already has every commit of that worktree.' % into)
    tree, conflicts = _foreseen(main['path'], into_head, head)
    raw = _names(_git(main['path'], 'diff', '--name-status', '--no-renames', '-z', into_head,
                      tree, '--'))
    written = list(zip(raw[::2], raw[1::2]))
    # before the first look at any of them: a name can lead out of the folder, or to a machine
    if any(_unsafe(n) for _, n in written):
        raise _Refused(UNSAFE_NAME)
    _no_way_out(main['path'], tree)
    full = [os.path.join(main['path'], n) for x, n in written if x != 'D']
    longest = max((len(p) for p in full
                   if len(p) >= MAX_PATH or len(os.path.dirname(p)) >= MAX_DIR), default=0)
    if longest and _git(main['path'], 'config', '--local', '--type=bool', '--get',
                        'core.longpaths', codes=(0, 1)).strip() != 'true':
        raise _Refused('A file the merge writes has a path too long for your git to read '
                       '(%d characters). Set it in this repository: git config core.longpaths '
                       'true, or merge in a terminal.' % longest)
    way = _in_the_way(main['path'], written, names)
    if way:
        raise _Refused('A file of yours that git does not track is in the way: %s. Move it '
                       'first.' % way)
    own = _untracked_rules(main['path'], written, names)
    if own:
        raise _Refused('An attributes file that git does not track sets how files are written '
                       'or merged, or cannot be read: %s. Archeus does not apply it: merge in a '
                       'terminal.' % shown(own))
    theirs = set(_names(_git(main['path'], 'diff', '--name-only', '--no-renames', '-z', base,
                             head, '--')))
    both = [n for n in _names(_git(main['path'], 'diff', '--name-only', '--no-renames', '-z',
                                   base, into_head, '--')) if n in theirs]
    for name, _, value in _attributes(main['path'], into_head, both, 'merge') if both else ():
        if value not in ('unspecified', 'set'):
            raise _Refused('A .gitattributes setting (merge) applies to %s, which both branches '
                           'changed. Archeus does not apply it: merge in a terminal.' % name)
    other = _would_write_otherwise(main['path'], tree, [n for x, n in written if x != 'D'],
                                   settings)
    if other:
        raise _Refused('A .gitattributes setting (%s) applies to %s. Archeus does not apply it, '
                       'so the file would be written differently: merge in a terminal.' % other)
    # cheap before the count of what stays behind, which may use up what is left of the time
    commits = int(_git(main['path'], 'rev-list', '--count',
                       '%s..%s' % (into_head, head)).strip())
    left, left_more = worktrees.uncommitted(
        source, _BY.get() or time.monotonic() + SECONDS)
    return {'gitdir': main['record'], 'path': main['path'], 'source': source['path'],
            'into': into, 'into_head': into_head, 'branch': branch, 'head': head, 'tree': tree,
            'conflicts': conflicts, 'written': [n for _, n in written],
            'common': os.path.normcase(main['common']), 'files': len(written),
            'commits': commits,
            'left_behind': left or 0, 'left_more': left_more}


def preview(repo_id, path, tree_id_, executions, missions, roots, homes):
    """What a merge would do, or why there would be none. Nothing is changed."""
    shown = lambda s: _shown_path(s, '', homes)
    empty = {'branch': '', 'head': '', 'into': '', 'into_head': '', 'commits': 0, 'files': 0,
             'left_behind': 0, 'conflicts': [], 'confirm': ''}
    by = time.monotonic() + SECONDS
    token, pins = _BY.set(by), _PINS.set(())
    try:
        _not_on_network(path)
        got = _looked(repo_id, path, tree_id_, executions, missions, roots, shown, False)
    except (_Refused, OSError) as e:
        if isinstance(e, OSError):
            log.exception('a worktree merge could not be read')
            e = 'The worktrees could not be read. Merge in a terminal.'
        why = str(e) if time.monotonic() < by else \
            'Not read: the time limit was reached. Merge in a terminal.'
        return dict(empty, status='refused', why=shown(why))
    finally:
        _BY.reset(token)
        _PINS.reset(pins)
    conflicts = [shown(n) for n in got['conflicts'][:FILES_SHOWN]]
    return dict(
        {k: got[k] for k in ('head', 'into_head', 'commits', 'files', 'left_behind')},
        status='conflict' if conflicts else 'ok', conflicts=conflicts,
        why='These files would conflict: %s. Merge in a terminal.' % ', '.join(conflicts)
        if conflicts else '',
        branch=shown(got['branch']), into=shown(got['into']),
        confirm='Merge branch %s into %s, writing into %s: %s changing %s, as one merge commit '
                'of Archeus\u2019s. %sThe repository\u2019s hooks do not run. Nothing is pushed.'
                % (shown(got['branch']), shown(got['into']), shown(got['path']),
                   _count(got['commits'], 'commit'),
                   _count(got['files'], 'file'),
                   _left(got['left_behind'], got['left_more'])))


def _left(n, more):
    if more:
        return ('What is not committed there stays behind: %sfiles could not all be counted. '
                % ('%d or more, ' % n if n else ''))
    return 'Not committed there, so left behind: %s. ' % _count(n, 'file') if n else ''


def _count(n, what):
    return '%d %s%s' % (n, what, '' if n == 1 else 's')


def merge(repo_id, path, tree_id_, head, into, into_head, executions, missions, roots, homes):
    """(the answer, what the event records or None). errors.Conflict when nothing was done."""
    if not all(re.fullmatch('[0-9a-f]{8,64}', h) for h in (head, into_head)):
        raise ValueError('a commit is named by 8 to 64 hexadecimal characters')
    shown = lambda s: _shown_path(s, '', homes)
    moved = errors.Conflict('A branch or commit has moved since you looked. Nothing was done: '
                            'read the worktrees again.')
    pins = _PINS.set(())
    try:
        _not_on_network(path)
        status, trees, _cut = worktrees.records(path)
        if worktrees.WINDOWS and status == 'ok' and trees and trees[0]['state'] == 'ok':
            done = _already(trees[0]['path'], into, into_head, head, shown)
            if done:
                return _merged(done, into, shown)
        common = os.path.normcase(trees[0]['common']) if trees else path
        with _lock:
            if common in _busy:
                raise _Refused('Another merge into this repository is running. Wait for it, '
                               'then read the worktrees again.')
            _busy.add(common)
        try:
            return _merge(repo_id, path, tree_id_, head, into, into_head, executions, missions,
                          roots, shown, moved)
        finally:
            with _lock:
                _busy.discard(common)
    except _Refused as e:
        raise errors.Conflict(shown(str(e))) from None
    finally:
        _PINS.reset(pins)


def _already(path, into, into_head, head, shown):
    """(commit, source branch) when HEAD is already the merge that was asked for."""
    if shown(_head(path)[0]) != into:
        return None
    # read as an object: `log` obeys settings that start programs
    commit = _git(path, 'rev-parse', '-q', '--verify', 'HEAD', codes=(0, 1)).strip()
    if not commit:
        return None
    header, _, message = _git(path, 'cat-file', 'commit', commit).partition('\n\n')
    fields = [line.split(' ', 1) for line in header.split('\n') if not line.startswith(' ')]
    parents = [v for k, v in fields if k == 'parent']
    subject = message.split('\n')[0]
    if len(parents) != 2 or parents[0] != into_head or not parents[1].startswith(head) \
            or not subject.startswith(MESSAGE):
        return None
    tree, conflicts = _foreseen(path, *parents)
    if conflicts or dict(fields).get('tree') != tree:
        return None
    return commit, subject[len(MESSAGE):]


def _merged(done, into, shown):
    commit, branch = done
    return ({'outcome': 'merged', 'commit': commit, 'files': [],
             'says': 'Merged %s into %s as commit %s. Nothing was pushed; the worktree and its '
                     'branch are still there.' % (shown(branch), shown(into), commit[:8])},
            {'branch': shown(branch), 'into': shown(into), 'commit': commit})


def _as_it_was(got):
    """What a merge that git refused must have left as it was."""
    def seen(name):
        try:
            st = os.lstat(os.path.join(got['path'], name))
        except OSError:
            return None
        return st.st_size, st.st_mtime_ns
    _none_open(got['gitdir'])
    return (_head(got['path']), _git(got['path'], 'ls-files', '-s', '-z'),
            [seen(n) for n in got['written']])


def _merge(repo_id, path, tree_id_, head, into, into_head, executions, missions, roots, shown,
           moved):
    from ...node.local import CORE_GIT_EMAIL, CORE_GIT_NAME

    def asked(got):
        return (shown(got['into']), got['into_head']) == (into, into_head) \
            and got['head'].startswith(head)
    got = _looked(repo_id, path, tree_id_, executions, missions, roots, shown, True)
    if not asked(got):
        raise moved
    conflicted = lambda names, how: (
        {'outcome': 'conflict', 'commit': None, 'files': [shown(n) for n in names[:FILES_SHOWN]],
         'says': 'Not merged: these files conflict: %s. %s Merge in a terminal.'
                 % (', '.join(shown(n) for n in names[:FILES_SHOWN]), how)}, None)
    if got['conflicts']:
        return conflicted(got['conflicts'], 'Nothing was changed.')
    # the commit is made from the tree that was foreseen; the checkout then only moves to it
    # git prefers author.* and committer.* of the repository to user.*
    identity = [a for who in ('user', 'author', 'committer')
                for a in ('-c', '%s.name=%s' % (who, CORE_GIT_NAME),
                          '-c', '%s.email=%s' % (who, CORE_GIT_EMAIL))]
    commit = _git(got['path'], *identity, 'commit-tree', '--no-gpg-sign',
                  got['tree'], '-p', got['into_head'], '-p', got['head'],
                  '-m', MESSAGE + got['branch']).strip()
    before = _as_it_was(got)
    # read once more, right before git is asked
    _none_open(got['gitdir'])
    if _head(got['path']) != (got['into'], got['into_head']) \
            or _head(got['source']) != (got['branch'], got['head']):
        raise moved
    unconfirmed = ({'outcome': 'unconfirmed', 'commit': None, 'files': [], 'says': UNCONFIRMED},
                   None)
    try:
        # the repository's options for this branch are emptied: they apply after any flag
        r = _run(got['path'], '-c', 'branch.%s.mergeOptions=' % got['into'], 'merge',
                 '--ff-only', '--no-overwrite-ignore', '--no-autostash', '--no-squash',
                 '--commit', '--no-verify-signatures', commit, timeout=120)
        if r is None:                        # it may still be running
            return unconfirmed
        refused = getattr(r, 'refused', False)     # git was never started
        if refused:
            pass
        elif r.returncode:
            untouched = _as_it_was(got) == before
        elif _head(got['path']) != (got['into'], commit):
            return unconfirmed
    except (OSError, _Refused):
        log.exception('a worktree merge was not confirmed')
        return unconfirmed
    if refused:
        raise _Refused(r.stderr)
    if r.returncode:
        log.warning('git refused a worktree merge: %s', r.stderr.strip())
        if not untouched:
            return unconfirmed
        raise _Refused('Git would not merge: a file here is in the way or changed since it '
                       'was read. Nothing was changed. Read the worktrees again.')
    return _merged((commit, got['branch']), got['into'], shown)


def record(tx, *, actor, repository_id, tree, head, into, into_head, derived):
    """One event per merge commit. The request is what the idempotency key is checked
    against; *derived* is what the merge made of it."""
    if actor.kind != 'user_device':
        raise errors.NotPermitted('only a user device merges a worktree')
    repo = lifecycle.load(tx, entities.Repository, repository_id).entity
    commit = derived['commit']
    # asked again after an answer that was lost: one merge is one event
    if tx.conn.execute("SELECT 1 FROM events WHERE subject_kind = 'repository' AND subject_id = ? "
                       'AND type = ? AND instr(payload, ?)', (repo.id, MERGED, commit)).fetchone():
        return {}
    tx.append(new_event(MERGED, Ref('repository', repo.id), actor,
                        payload={'branch': derived['branch'], 'into': into, 'commit': commit},
                        workspace=repo.workspace_id, project=repo.project_id))
    return {}
