"""The committed head of one worktree merged into the branch of the repository's main worktree
(inventory row 47, last piece). This writes into a person's own checkout, so it is refused
wherever Core's guarded git, which reads no setting but the repository's own, would not write
what the person's git writes. Nothing is pushed, committed for them or removed."""

import contextvars
import logging
import os
import re
import threading
import time

from ...infra import paths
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

_busy, _lock = set(), threading.Lock()
#: seconds a preview has (the terminal reads with a 10 s limit); a merge has no limit of its own
SECONDS = 8
_BY = contextvars.ContextVar('merge_preview_by', default=None)


INSIDE = ('There is a repository inside a worktree (a submodule or a nested clone): merge it '
          'in a terminal.')


class _Refused(Exception):
    pass


def _open_missions(conn):
    from ...infra.db import rows
    return [r.entity.id for state in states.states('mission')
            if state not in states.terminal('mission')
            for r in rows.where(conn, entities.Mission, state=state)]


def recorded(conn, repo_id):
    """(folder, live executions, unfinished missions) from Core's records."""
    path, executions, _sessions = worktrees.recorded(conn, repo_id)
    return path, executions, _open_missions(conn)


def _git(path, *args, stdin=None, codes=(0,)):
    from ...node.local import LocalNode         # local: top-level loads subprocess
    r = LocalNode.project_git(path, list(args), stdin, _BY.get())
    if r is None or r.returncode not in codes:
        raise _Refused('Git could not read the repository.')
    return r.stdout


def _names(out):
    return [n for n in out.split('\0') if n]


def _head(path):
    """(branch or '', commit or '') of the checkout at *path*."""
    return (_git(path, 'symbolic-ref', '-q', '--short', 'HEAD', codes=(0, 1)).strip(),
            _git(path, 'rev-parse', '-q', '--verify', 'HEAD', codes=(0, 1)).strip())


def _changed(path):
    """(the tracked files that differ from HEAD, those of them that differ in line endings
    only, every tracked name). Contents are compared, not git's remembered size and time, which would hide a
    checkout that Core's git reads otherwise than the person's."""
    # ponytail: every tracked file is read each time; keep what was hashed if this gets slow
    entries = [(e.split(), name) for e, _, name in
               (x.partition('\t') for x in _names(_git(path, 'ls-files', '-s', '-z')))]
    if any(meta[0] == '160000' and os.path.lexists(os.path.join(path, name, '.git'))
           for meta, name in entries):
        raise _Refused(INSIDE)
    files = [(meta[1], name) for meta, name in entries if meta[0] in ('100644', '100755')]
    if any('\n' in n or '\ufffd' in n for _, n in files):
        raise _Refused('A file name here cannot be read.')
    changed = set(_names(_git(path, 'diff', '--cached', '--name-only', '--no-renames', '-z',
                              'HEAD', '--')))
    # git would read through a junction, wherever it leads
    for folder in {n.rsplit('/', k)[0] for _, n in files for k in range(1, n.count('/') + 1)}:
        try:
            st = os.lstat(os.path.join(path, folder))
        except OSError:
            continue
        if worktrees._is_link(st):
            raise _Refused('A folder inside the main worktree is a link or junction: merge '
                           'in a terminal.')
    there = [(oid, n) for oid, n in files if os.path.isfile(os.path.join(path, n))]
    changed.update(n for _, n in set(files) - set(there))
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
    return changed, endings, {name for _, name in entries}


def _foreseen(path, into_head, head):
    """(the tree the merge would make, the files that would conflict). No file, ref or index
    changes; git does add the merged objects to its store."""
    out = _git(path, '-c', 'merge.directoryRenames=false', 'merge-tree', '--write-tree',
               '--name-only', '--no-messages', '-z', into_head, head, codes=(0, 1))
    tree, *conflicts = _names(out)
    return tree, list(dict.fromkeys(conflicts))


def _in_the_way(path, written, names):
    """The first of the paths the merge writes where a file that is not git's stands, or a
    link leads elsewhere: git overwrites an ignored file without a word."""
    tracked = {n.casefold() for n in names}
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
            if part.casefold() in tracked:
                continue
            if n < len(parts) and os.path.isdir(os.path.join(path, part)):
                continue
            if letter == 'A' or n < len(parts):
                return part
    return None


def _would_write_otherwise(path, tree, names):
    """(attribute, file) for the first file the merge writes whose bytes a setting changes."""
    if not names:
        return None
    crlf = _git(path, 'config', '--get', 'core.autocrlf', codes=(0, 1)).strip().lower() \
        in ('true', 'yes', 'on', '1')
    got = _git(path, 'check-attr', '--source=' + tree, '-z', '--stdin', *ATTRIBUTES,
               stdin=''.join(n + '\0' for n in names)).split('\0')
    for name, attribute, value in zip(got[::3], got[1::3], got[2::3]):
        if value == 'unspecified':
            continue
        if (attribute in ('filter', 'working-tree-encoding', 'ident') and value != 'unset'
                or attribute == 'eol' and value == ('lf' if crlf else 'crlf')
                or attribute in ('text', 'crlf') and value == 'unset' and crlf
                or attribute == 'crlf' and value == 'input' and crlf):
            return attribute, name
    return None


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


def _looked(repo_id, path, tree_id_, executions, missions):
    """Everything the confirmation names and the merge needs; _Refused says why there is
    none."""
    from ...node.local import LocalNode
    if not worktrees.WINDOWS:
        raise _Refused('Archeus merges worktrees on Windows only for now.')
    trees, main, source = _pick(path, tree_id_, repo_id)
    # each HEAD's text, as records() read it, and one question for both commits
    into, branch = main['branch'], source['branch']
    if not into:
        raise _Refused('The main worktree is not on a branch (detached HEAD).')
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
    inside = LocalNode.nested_repositories(source['path'])
    if inside is None or inside:
        raise _Refused(INSIDE)
    changed, endings, names = _changed(main['path'])
    if changed:
        if changed == endings:
            raise _Refused(
                'The files here have Windows line endings from a setting Archeus does not read '
                '(your own git settings, or .gitattributes). If it is core.autocrlf, set it in '
                'this repository: git config core.autocrlf true. Otherwise merge in a terminal.')
        raise _Refused('The main worktree has uncommitted changes to tracked files (or files a '
                       'filter or line-ending setting rewrites, which Archeus does not run). '
                       'Commit or stash them, or merge in a terminal.')
    base = LocalNode.git_merge_base(main['path'], head, into_head)
    if not base:
        raise _Refused('The two branches have no commit in common: merge them in a terminal.')
    if base == head:
        raise _Refused('Nothing to merge: %s already has every commit of that worktree.' % into)
    tree, conflicts = _foreseen(main['path'], into_head, head)
    raw = _names(_git(main['path'], 'diff', '--name-status', '--no-renames', '-z', into_head,
                      tree, '--'))
    written = list(zip(raw[::2], raw[1::2]))
    way = _in_the_way(main['path'], written, names)
    if way:
        raise _Refused('A file of yours that git does not track is in the way: %s. Move it '
                       'first.' % way)
    other = _would_write_otherwise(main['path'], tree, [n for x, n in written if x != 'D'])
    if other:
        raise _Refused('A .gitattributes setting (%s) applies to %s. Archeus does not apply it, '
                       'so the file would be written differently: merge in a terminal.' % other)
    left, left_more = worktrees.uncommitted(
        source, _BY.get() or time.monotonic() + SECONDS)
    return {'gitdir': main['record'], 'path': main['path'], 'source': source['path'], 'into': into, 'into_head': into_head,
            'branch': branch, 'head': head, 'tree': tree, 'conflicts': conflicts,
            'common': os.path.normcase(main['common']), 'files': len(written),
            'commits': int(_git(main['path'], 'rev-list', '--count',
                                '%s..%s' % (into_head, head)).strip()),
            'left_behind': left or 0, 'left_more': left_more}


def preview(repo_id, path, tree_id_, executions, missions, homes):
    """What a merge would do, or why there would be none. Nothing is changed."""
    shown = lambda s: _shown_path(s, '', homes)
    empty = {'branch': '', 'head': '', 'into': '', 'into_head': '', 'commits': 0, 'files': 0,
             'left_behind': 0, 'conflicts': [], 'confirm': ''}
    by = time.monotonic() + SECONDS
    token = _BY.set(by)
    try:
        got = _looked(repo_id, path, tree_id_, executions, missions)
    except _Refused as e:
        why = str(e) if time.monotonic() < by else \
            'Not read: the time limit was reached. Merge in a terminal.'
        return dict(empty, status='refused', why=shown(why))
    finally:
        _BY.reset(token)
    conflicts = [shown(n) for n in got['conflicts'][:FILES_SHOWN]]
    return dict(
        {k: got[k] for k in ('head', 'into_head', 'commits', 'files', 'left_behind')},
        status='conflict' if conflicts else 'ok', conflicts=conflicts,
        why='These files would conflict: %s. Merge in a terminal.' % ', '.join(conflicts)
        if conflicts else '',
        branch=shown(got['branch']), into=shown(got['into']),
        confirm='Merge branch %s into %s: %s changing %s, as one merge commit of Archeus\u2019s. '
                '%sThe repository\u2019s hooks do not run. Nothing is pushed.'
                % (shown(got['branch']), shown(got['into']), _count(got['commits'], 'commit'),
                   _count(got['files'], 'file'),
                   _left(got['left_behind'], got['left_more'])))


def _left(n, more):
    if more:
        return ('What is not committed there stays behind: %sfiles could not all be counted. '
                % ('%d or more, ' % n if n else ''))
    return 'Not committed there, so left behind: %s. ' % _count(n, 'file') if n else ''


def _count(n, what):
    return '%d %s%s' % (n, what, '' if n == 1 else 's')


def merge(repo_id, path, tree_id_, head, into, into_head, executions, missions, homes):
    """(the answer, what the event records or None). errors.Conflict when nothing was done."""
    if not all(re.fullmatch('[0-9a-f]{8,64}', h) for h in (head, into_head)):
        raise ValueError('a commit is named by 8 to 64 hexadecimal characters')
    shown = lambda s: _shown_path(s, '', homes)
    moved = errors.Conflict('A branch or commit has moved since you looked. Nothing was done: '
                            'read the worktrees again.')
    try:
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
                          shown, moved)
        finally:
            with _lock:
                _busy.discard(common)
    except _Refused as e:
        raise errors.Conflict(shown(str(e))) from None


def _already(path, into, into_head, head, shown):
    """(commit, source branch) when HEAD is already the merge that was asked for."""
    if shown(_head(path)[0]) != into:
        return None
    parents = _git(path, 'log', '-1', '--format=%H %P%x00%s', 'HEAD', codes=(0, 128))
    ids, _, subject = parents.strip().partition('\0')
    ids = ids.split()
    if len(ids) == 3 and ids[1] == into_head and ids[2].startswith(head) \
            and subject.startswith('archeus: merge branch '):
        return ids[0], subject[len('archeus: merge branch '):]
    return None


def _merged(done, into, shown):
    commit, branch = done
    return ({'outcome': 'merged', 'commit': commit, 'files': [],
             'says': 'Merged %s into %s as commit %s. Nothing was pushed; the worktree and its '
                     'branch are still there.' % (shown(branch), shown(into), commit[:8])},
            {'branch': shown(branch), 'into': shown(into), 'commit': commit})


def _merge(repo_id, path, tree_id_, head, into, into_head, executions, missions, shown, moved):
    from ...node.local import LocalNode

    def asked(got):
        return (shown(got['into']), got['into_head']) == (into, into_head) \
            and got['head'].startswith(head)
    got = _looked(repo_id, path, tree_id_, executions, missions)
    if not asked(got):
        raise moved
    conflicted = lambda names, how: (
        {'outcome': 'conflict', 'commit': None, 'files': [shown(n) for n in names[:FILES_SHOWN]],
         'says': 'Not merged: these files conflict: %s. %s Merge in a terminal.'
                 % (', '.join(shown(n) for n in names[:FILES_SHOWN]), how)}, None)
    if got['conflicts']:
        return conflicted(got['conflicts'], 'Nothing was changed.')
    # read once more, right before git is asked
    _none_open(got['gitdir'])
    if _head(got['path']) != (got['into'], got['into_head']) \
            or _head(got['source']) != (got['branch'], got['head']):
        raise moved
    unconfirmed = ({'outcome': 'unconfirmed', 'commit': None, 'files': [], 'says': UNCONFIRMED},
                   None)
    try:
        outcome, result = LocalNode.git_merge(
            got['path'], got['head'], 'archeus: merge branch %s' % got['branch'],
            into=got['into'])
        if outcome == 'conflict':
            return conflicted(result, 'The merge was rolled back.')
        parents = _git(got['path'], 'log', '-1', '--format=%P %T', result).split()
        if _head(got['path']) != (got['into'], result) \
                or parents != [got['into_head'], got['head'], got['tree']]:
            return unconfirmed
    except (OSError, _Refused):
        log.exception('a worktree merge was not confirmed')
        return unconfirmed
    return _merged((result, got['branch']), got['into'], shown)


def record(tx, *, actor, repository_id, branch, into, commit):
    if actor.kind != 'user_device':
        raise errors.NotPermitted('only a user device merges a worktree')
    repo = lifecycle.load(tx, entities.Repository, repository_id).entity
    # asked again after an answer that was lost: one merge is one event
    if tx.conn.execute("SELECT 1 FROM events WHERE subject_kind = 'repository' AND subject_id = ? "
                       'AND type = ? AND instr(payload, ?)', (repo.id, MERGED, commit)).fetchone():
        return {}
    tx.append(new_event(MERGED, Ref('repository', repo.id), actor,
                        payload={'branch': branch, 'into': into, 'commit': commit},
                        workspace=repo.workspace_id, project=repo.project_id))
    return {}
