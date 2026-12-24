"""Inventory row 47, first half: a repository's worktrees listed and compared. Read-only,
`control`, masked and bounded."""

import builtins
import hashlib
import json
import os
import subprocess
import sys
import time

import pytest

from archeus.core.homes import Homes
from archeus.harnesses.sessions import FakeSessions

from v1.integration.test_execution_http import _observe_token, _post
from v1.integration.test_sessions_http import core  # noqa: F401

pytestmark = pytest.mark.skipif(sys.platform != 'win32',
                                reason='Core runs git in a project repository on Windows only')

SECRET = 'sk-ant-api03-' + 'Q' * 40
KEYBODY = 'MIIB' + 'k' * 60


def git(cwd, *args):
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    r = subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid',
                        '-c', 'commit.gpgsign=false', *args], cwd=str(cwd), env=env,
                       capture_output=True, stdin=subprocess.DEVNULL, check=True)
    return r.stdout.decode()


def write(root, name, text):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode('utf-8'))


def repo(path, files=None):
    path.mkdir(parents=True)
    git(path, 'init', '-q', '-b', 'main')
    for name, text in (files or {'a.txt': 'one\ntwo\n'}).items():
        write(path, name, text)
    git(path, 'add', '-A')
    git(path, 'commit', '-qm', 'base')
    return path


def tree(main, name, *args):
    path = main.parent / name
    git(main, 'worktree', 'add', *(args or ('-b', name)), str(path))
    return path


def register(tc, root, name='p'):
    r = _post(tc, '/v1/projects', {'name': name, 'root_paths': [str(root)]})
    assert r.status == 200, r.json()
    pid = r.json()['project']['id']
    return tc.http('GET', '/v1/projects/%s' % pid).json()['repositories'][0]['id']


def listed(tc, rid, **kw):
    return tc.http('GET', '/v1/repositories/%s/worktrees' % rid, **kw)


def by_name(tc, rid):
    got = listed(tc, rid)
    assert got.status == 200, got.json()
    return {t['name']: t for t in got.json()['trees']}


def diff(tc, rid, tid, of, **kw):
    return tc.http('GET', '/v1/repositories/%s/worktrees/diff?tree=%s&of=%s' % (rid, tid, of), **kw)


def texts(got):
    return [(x['kind'], x['text']) for x in got.json()['lines']]


def test_the_list_says_what_state_each_worktree_is_in(core, tmp_path):
    main = repo(tmp_path / 'main')
    clean = tree(main, 'clean')
    write(clean, 'a.txt', 'one\ntwo\nthree\n')
    git(clean, 'commit', '-qam', 'ahead')
    loose = tree(main, 'loose', '--detach')
    write(loose, 'a.txt', 'loose\n')
    write(loose, 'new.txt', 'n\n')                 # not added: not counted here
    git(main, 'worktree', 'lock', str(tree(main, 'kept')))
    gone = tree(main, 'gone')
    os.rename(gone, tmp_path / 'moved-away')
    tree(main, 'fresh', '--orphan', '-b', 'fresh')
    other = tree(main, 'broken')
    (other / '.git').unlink()                              # git hides it, and a hidden
    write(other, '.git', 'gitdir: %s\n' % (tmp_path / 'elsewhere'))     # file is not rewritten
    linked = tree(main, 'linked')
    os.rename(linked, tmp_path / 'linked-target')
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(linked), str(tmp_path / 'linked-target')],
                   check=True, capture_output=True)
    before = (main / '.git' / 'index').read_bytes()
    rid = register(core, main)
    got = by_name(core, rid)
    assert got['main']['main'] and got['main']['state'] == 'ok' and got['main']['changed'] == 0
    assert (got['clean']['ahead'], got['clean']['behind'], got['clean']['against']) == (1, 0, 'main')
    assert got['clean']['branch'] == 'clean' and got['clean']['changed'] == 0
    assert got['loose']['detached'] and got['loose']['changed'] == 1
    assert got['kept']['locked'] and got['kept']['state'] == 'ok'
    assert got['gone']['state'] == 'gone' and got['gone']['changed'] is None
    assert got['fresh']['unborn'] and got['fresh']['state'] == 'ok'
    assert got['broken']['state'] == 'unreadable'
    assert got['linked']['state'] == 'link'
    assert (main / '.git' / 'index').read_bytes() == before      # nothing is written


def test_a_bare_repository_is_listed_as_bare(core, tmp_path):
    main = repo(tmp_path / 'main')
    tree(main, 'side')
    rid = register(core, main)
    git(main, 'config', 'core.bare', 'true')
    got = by_name(core, rid)
    assert got['main']['state'] == 'bare' and got['main']['main'] and got['main']['changed'] is None
    assert got['side']['state'] == 'ok' and got['side']['branch'] == 'side'


def around(monkeypatch, fn):
    """Every git question of a comparison or list goes through fn(ask, folder, args, ...)."""
    from archeus.node.local import LocalNode
    real = LocalNode.tree_session

    def session(workdir, body, **kw):
        return real(workdir, lambda ask: body(
            lambda args, *a, **k: fn(ask, workdir, args, *a, **k)), **kw)
    monkeypatch.setattr(LocalNode, 'tree_session', staticmethod(session))


def mark_away(monkeypatch, away):
    """The network rule, with a local folder standing for the share: the one function that
    decides says *away* is not to be touched, and every touch below it is recorded."""
    from archeus.infra import folders
    from archeus.node.local import LocalNode
    root = os.path.normcase(str(away))
    real_away = folders._away
    monkeypatch.setattr(folders, '_away', lambda p: folders.NETWORK
                        if os.path.normcase(os.path.normpath(p)).startswith(root)
                        else real_away(p))
    touched = []

    def guard(real):
        def call(path, *a, **kw):
            if os.path.normcase(str(path)).startswith(root + os.sep):
                touched.append(str(path))
            return real(path, *a, **kw)
        return call
    for owner, name in ((os, 'stat'), (os, 'lstat'), (os, 'listdir'), (os, 'scandir'),
                        (os, 'readlink'), (builtins, 'open'),
                        # some of these go to the system without passing through `os.stat`
                        (os.path, 'realpath'), (os.path, 'exists'), (os.path, 'lexists'),
                        (os.path, 'isdir'), (os.path, 'isfile'), (os.path, 'islink')):
        monkeypatch.setattr(owner, name, guard(getattr(owner, name)))
    real_git = LocalNode.tree_session

    def asked(workdir, *a, **kw):
        if os.path.normcase(str(workdir)).startswith(root):
            touched.append(str(workdir))
        return real_git(workdir, *a, **kw)
    monkeypatch.setattr(LocalNode, 'tree_session', staticmethod(asked))
    return touched


def test_a_worktree_on_a_network_path_is_named_and_never_touched(core, tmp_path, monkeypatch):
    main = repo(tmp_path / 'main')
    away = tmp_path / 'away'
    away.mkdir()
    far = away / 'far'
    git(main, 'worktree', 'add', '-b', 'far', str(far))
    rid = register(core, main)
    touched = mark_away(monkeypatch, away)
    got = by_name(core, rid)
    assert got['far']['state'] == 'network' and got['main']['state'] == 'ok' and not touched
    assert diff(core, rid, got['far']['id'], 'working').json()['status'] == 'network'
    assert not touched


def test_a_git_folder_that_is_a_junction_is_not_followed(core, tmp_path):
    main = repo(tmp_path / 'main')
    side = tree(main, 'side')
    rid = register(core, main)
    (side / '.git').unlink()
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(side / '.git'), str(main / '.git')],
                   check=True, capture_output=True)
    assert by_name(core, rid)['side']['state'] == 'unreadable'


def test_a_dot_git_that_is_a_junction_names_no_git_folder(tmp_path):
    from archeus.core.world import worktrees
    main = repo(tmp_path / 'main')
    (tmp_path / 'folder').mkdir()
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(tmp_path / 'folder' / '.git'),
                    str(main / '.git')], check=True, capture_output=True)
    assert worktrees._gitdir(str(main)) and worktrees._gitdir(str(tmp_path / 'folder')) is None


def test_two_worktrees_that_changed_one_file_are_named(core, tmp_path):
    main = repo(tmp_path / 'main', {'a.txt': 'a\n', 'b.txt': 'b\n'})
    one, two, three = tree(main, 'one'), tree(main, 'two'), tree(main, 'three')
    write(one, 'a.txt', 'one\n')
    git(one, 'commit', '-qam', 'one')                  # committed on one, uncommitted on two
    write(two, 'a.txt', 'two\n')
    write(three, 'b.txt', 'three\n')
    got = listed(core, register(core, main)).json()
    ids = {t['name']: t['id'] for t in got['trees']}
    assert [(sorted((o['a'], o['b'])), o['count'], o['files']) for o in got['overlaps']] == [
        (sorted((ids['one'], ids['two'])), 1, ['a.txt'])]
    assert got['overlaps_unknown'] == []


def test_the_working_staged_and_branch_comparisons(core, tmp_path):
    main = repo(tmp_path / 'main')
    side = tree(main, 'side')
    write(side, 'a.txt', 'one\ncommitted\n')
    git(side, 'commit', '-qam', 'c')
    write(side, 'a.txt', 'one\nstaged\n')
    git(side, 'add', 'a.txt')
    write(side, 'a.txt', 'one\nworking\n')
    write(side, 'new.txt', 'n\n')
    rid = register(core, main)
    tid = by_name(core, rid)['side']['id']
    working, staged, branch = (diff(core, rid, tid, of) for of in ('working', 'staged', 'branch'))
    assert working.json()['status'] == staged.json()['status'] == branch.json()['status'] == 'ok'
    assert ('del', 'staged') in texts(working) and ('add', 'working') in texts(working)
    assert any(k == 'note' and 'new.txt' in t for k, t in texts(working))
    assert ('del', 'committed') in texts(staged) and ('add', 'staged') in texts(staged)
    assert ('del', 'two') in texts(branch) and ('add', 'committed') in texts(branch)
    assert ('add', 'staged') not in texts(branch)
    main_id = by_name(core, rid)['main']['id']
    assert diff(core, rid, main_id, 'branch').json()['status'] == 'main'
    assert diff(core, rid, tid, 'everything').status == 400


def test_a_file_saved_while_a_comparison_is_read_never_lends_its_content(core, tmp_path,
                                                                        monkeypatch):
    main = repo(tmp_path / 'main', {'a.txt': 'x\n', 'b.txt': 'x\n'})
    side = tree(main, 'side')
    write(side, 'b.txt', 'content of b\n')
    rid = register(core, main)
    tid = by_name(core, rid)['side']['id']
    def saving(ask, workdir, args, *a, **kw):
        got = ask(args, *a, **kw)
        if 'diff' in args:                          # an agent saves a file after this answer
            write(side, 'a.txt', 'content of a\n')
        return got
    around(monkeypatch, saving)
    lines = texts(diff(core, rid, tid, 'working'))
    under = None
    for kind, text in lines:
        if text.endswith('(changed)'):
            under = text.split()[0]
        elif kind == 'add':
            assert text == 'content of %s' % under[0], lines
    assert ('add', 'content of b') in lines


def test_a_tree_id_is_resolved_against_the_list_of_this_repository(core, tmp_path):
    main = repo(tmp_path / 'main')
    gone = tree(main, 'gone')
    rid = register(core, main)
    other = repo(tmp_path / 'other' / 'main')
    theirs = register(core, other, 'q')
    ids = {n: t['id'] for n, t in by_name(core, rid).items()}
    for tid in (by_name(core, theirs)['main']['id'], '0' * 24, '', str(gone).replace('\\', '/')):
        assert diff(core, rid, tid, 'working').status == 404, tid
    assert diff(core, rid, ids['gone'], 'working').status == 200
    git(main, 'worktree', 'remove', str(gone))
    assert diff(core, rid, ids['gone'], 'working').status == 404
    assert listed(core, 'repo_nope').status == 404


def test_no_secret_and_no_home_folder_leaves_core(core, tmp_path):
    home = tmp_path / 'someoneq'
    pem = ['-----BEGIN PRIVATE KEY-----'] + [KEYBODY] * 10 + ['-----END PRIVATE KEY-----']
    main = repo(home / 'main', {'conf': '\n'.join(pem) + '\n', 'b': 'x\n'})
    _post(core, '/v1/accounts', {'harness_id': 'fake_a', 'label': 'h', 'auth_kind': 'api_key',
                                 'home_ref': str(home)})
    side = tree(main, 'side')
    pem[5] = 'MIIB' + 'z' * 60                            # the BEGIN line is outside the hunk
    write(side, 'conf', '\n'.join(pem) + '\n')
    write(side, 'b', 'key = %s\nat %s/x\n' % (SECRET, home))
    write(side, SECRET, 'x\n')
    rid = register(core, main)
    got = listed(core, rid)
    shown = diff(core, rid, by_name(core, rid)['side']['id'], 'working')
    assert shown.json()['status'] == 'ok' and any(k == 'add' for k, _ in texts(shown))
    body = json.dumps([got.json(), shown.json()])
    for leaked in (SECRET[14:30], 'k' * 20, 'z' * 20, 'someoneq'):
        assert leaked not in body, leaked


def test_no_program_the_repository_configures_is_run(core, tmp_path):
    main = repo(tmp_path / 'main', {'a.txt': 'one\n', 'b.md': 'one\n',
                                    '.gitattributes': '*.txt filter=x diff=x\n'})
    side = tree(main, 'side')
    ran = tmp_path / 'ran'
    ran.mkdir()
    hook = tmp_path / 'hooks'
    hook.mkdir()
    mark = lambda n: "sh -c 'echo x > %s; cat'" % str(ran / n).replace('\\', '/')
    for name in ('post-index-change', 'pre-commit'):
        write(hook, name, '#!/bin/sh\necho x > %s\n' % str(ran / name).replace('\\', '/'))
    for key, value in (('core.hooksPath', str(hook).replace('\\', '/')),
                       ('core.fsmonitor', mark('fsmonitor')), ('diff.external', mark('external')),
                       ('diff.x.command', mark('command')), ('diff.x.textconv', mark('textconv')),
                       ('filter.x.clean', mark('clean')), ('filter.x.smudge', mark('smudge')),
                       ('diff.orderFile', str(tmp_path / 'no-such-file').replace('\\', '/'))):
        git(main, 'config', key, value)
    write(side, 'a.txt', 'two\n')
    write(main, 'a.txt', 'three\n')
    rid = register(core, main)
    for f in ran.iterdir():
        f.unlink()
    got = by_name(core, rid)
    assert got['side']['changed'] == 1
    for of in ('working', 'staged', 'branch'):
        shown = diff(core, rid, got['side']['id'], of).json()
        assert shown['status'] == 'ok', (of, shown)
    assert ('add', 'two') in texts(diff(core, rid, got['side']['id'], 'working'))
    assert [p.name for p in ran.iterdir()] == []
    # unguarded, each kind does run: the fixture could have left a marker
    git(main, 'config', '--unset', 'diff.orderFile')
    write(side, 'b.md', 'two\n')
    os.utime(side / '.gitattributes', (1, 1))              # a stat change: status writes the index
    git(side, 'status')
    git(side, 'diff')
    git(side, 'diff', '--no-ext-diff')
    assert {p.name for p in ran.iterdir()} >= {
        'post-index-change', 'fsmonitor', 'external', 'command', 'textconv', 'clean'}


def test_the_lists_are_not_read_without_control(core, tmp_path):
    main = repo(tmp_path / 'main')
    rid = register(core, main)
    tid = by_name(core, rid)['main']['id']
    token = _observe_token(core)
    for got in (listed(core, rid, token=token), diff(core, rid, tid, 'working', token=token)):
        assert got.status == 403 and got.json()['detail']['scope'] == 'control'


def test_every_bound_is_said(core, tmp_path, monkeypatch):
    from archeus.core.world import worktrees
    main = repo(tmp_path / 'main', {'a.txt': 'x\n', 'b.txt': 'x\n'})
    side = tree(main, 'side')
    tree(main, 'more')
    write(side, 'a.txt', 'y\n' * 50 + 'z' * 5000 + '\n')
    write(side, 'b.txt', 'y\n' * 50)
    rid = register(core, main)
    tid = by_name(core, rid)['side']['id']
    monkeypatch.setattr(worktrees, 'DIFF_SHOWN', 10)
    got = diff(core, rid, tid, 'working').json()
    assert len(got['lines']) == 10 and got['omitted'] > 0
    monkeypatch.setattr(worktrees, 'DIFF_SHOWN', 2000)
    assert diff(core, rid, tid, 'working').json()['cut_lines'] == 1
    monkeypatch.setattr(worktrees, 'DIFF_FILES', 1)
    assert diff(core, rid, tid, 'working').json()['files_omitted'] == 1
    monkeypatch.setattr(worktrees, 'DIFF_READ', 100)
    assert diff(core, rid, tid, 'working').json()['cut'] is True
    monkeypatch.setattr(worktrees, 'FILES', 1)
    got = by_name(core, rid)['side']
    assert got['changed'] == 1 and got['changed_cut'] is True
    monkeypatch.setattr(worktrees, 'TREES', 2)
    got = listed(core, rid).json()
    assert len(got['trees']) == 2 and got['trees_cut'] is True
    monkeypatch.setattr(worktrees, 'SECONDS', 0)
    got = listed(core, rid).json()
    assert got['time_cut'] is True and {t['state'] for t in got['trees']} == {'timed_out'}


def test_a_session_working_in_a_worktree_is_named(core, tmp_path):
    main = repo(tmp_path / 'main')
    side = tree(main, 'side')
    rid = register(core, main)
    FakeSessions('fake_a').write('s-1', [])
    sid = _post(core, '/v1/sessions', {'harness_id': 'fake_a', 'cwd': str(side),
                                       'provider_session_ref': 's-1'}).json()['id']
    got = by_name(core, rid)
    assert [s['id'] for s in got['side']['sessions']] == [sid] and got['main']['sessions'] == []


def test_a_live_execution_is_placed_in_the_deepest_worktree_that_holds_it(tmp_path):
    from archeus.core.world import worktrees
    trees = [{'path': str(tmp_path)}, {'path': str(tmp_path / 'inner')}]
    worktrees.place(trees, 'executions', [(str(tmp_path / 'inner' / 'src'), {'id': 'e1'}),
                                          (str(tmp_path), {'id': 'e2'}),
                                          (str(tmp_path) + 'x', {'id': 'e3'})])
    assert [[e['id'] for e in t['executions']] for t in trees] == [['e2'], ['e1']]


def test_a_patch_is_matched_to_its_file_by_name():
    from archeus.core.world import worktrees
    for name in ('a.txt', 'with space b/c.py'):
        assert worktrees._named('diff --git a/%s b/%s' % (name, name)) == name
    assert worktrees._named('diff --git "a/q\\tz" "b/q\\tz"') == 'q\tz'


def junction(link, target):
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                   check=True, capture_output=True)


def rewrite(dot, text):
    dot.unlink()                                  # git hides it, and a hidden file is not
    dot.write_text(text, encoding='utf-8')        # rewritten


def body(*answers):
    return json.dumps([a.json() for a in answers])


def side_of(core, tmp_path, files=None):
    main = repo(tmp_path / 'main', files)
    side = tree(main, 'side')
    rid = register(core, main)
    return main, side, rid, by_name(core, rid)['side']['id']


def test_a_folder_inside_a_worktree_that_is_a_link_is_not_looked_at(core, tmp_path):
    main, side, rid, tid = side_of(core, tmp_path, {'a.txt': 'x\n', 'sub/notes.txt': 'in\n'})
    outside = tmp_path / 'outside'
    write(outside, 'notes.txt', 'content from outside\n')
    write(outside, 'named-outside.txt', 'n\n')
    os.rename(side / 'sub', tmp_path / 'was-sub')
    junction(side / 'sub', outside)
    got, shown = listed(core, rid), diff(core, rid, tid, 'working')
    assert shown.json()['status'] == 'ok'
    said = body(got, shown)
    assert 'from outside' not in said and 'named-outside' not in said
    assert by_name(core, rid)['side']['changed'] == 0
    assert by_name(core, rid)['side']['behind_links'] == ['sub']
    assert ('note', 'Behind a link, not looked at: sub') in texts(shown)


def test_a_link_inside_the_git_folder_is_not_followed(core, tmp_path):
    main, side, rid, tid = side_of(core, tmp_path)
    outside = tmp_path / 'outside'
    os.rename(main / '.git' / 'refs' / 'tags', outside)
    junction(main / '.git' / 'refs' / 'tags', outside)
    assert listed(core, rid).json()['status'] == 'link'
    assert diff(core, rid, tid, 'working').json()['status'] == 'link'


def test_a_record_that_points_at_another_repository_is_unreadable(core, tmp_path):
    main, side, rid, tid = side_of(core, tmp_path)
    other = repo(tmp_path / 'other', {'theirs.txt': 'of another repository\n'})
    write(main / '.git' / 'worktrees' / 'side', 'commondir',
          str(other / '.git').replace('\\', '/') + '\n')
    assert by_name(core, rid)['side']['state'] == 'unreadable'
    shown = diff(core, rid, tid, 'staged')
    assert shown.json()['status'] == 'unreadable' and 'theirs' not in body(shown)


def test_a_commondir_in_the_main_git_folder_is_not_believed(core, tmp_path):
    main = repo(tmp_path / 'main')
    rid = register(core, main)
    other = repo(tmp_path / 'other', {'theirs.txt': 'of another repository\n'})
    tree(other, 'their-side')
    write(main / '.git', 'commondir', str(other / '.git').replace('\\', '/') + '\n')
    got = listed(core, rid)
    assert got.json()['status'] == 'unreadable' and 'their-side' not in body(got)


def test_a_registered_folder_that_is_itself_a_linked_worktree_is_listed(core, tmp_path):
    main = repo(tmp_path / 'main')
    got = by_name(core, register(core, tree(main, 'side')))
    assert {n: t['state'] for n, t in got.items()} == {'main': 'ok', 'side': 'ok'}


def test_a_folder_changed_under_git_to_another_repository_is_unreadable(core, tmp_path,
                                                                        monkeypatch):
    from archeus.node.local import LocalNode
    main, side, rid, tid = side_of(core, tmp_path)
    other = repo(tmp_path / 'other', {'theirs.txt': 'of another repository\n'})
    real = LocalNode.tree_session

    def swapping(workdir, *a, **kw):
        if os.path.normcase(str(workdir)) == os.path.normcase(str(side)):
            rewrite(side / '.git', 'gitdir: %s\n' % str(other / '.git').replace('\\', '/'))
        return real(workdir, *a, **kw)
    monkeypatch.setattr(LocalNode, 'tree_session', staticmethod(swapping))
    shown = diff(core, rid, tid, 'staged')
    assert shown.json()['status'] == 'unreadable' and 'theirs' not in body(shown)


def test_new_files_are_found_without_git_walking_the_folder(core, tmp_path):
    main, side, rid, tid = side_of(core, tmp_path,
                                   {'a.txt': 'x\n', '.gitignore': '*.log\nbuilt/\n'})
    write(side, 'new.txt', 'n\n')
    write(side, 'deep/er/new.txt', 'n\n')
    write(side, 'noise.log', 'n\n')
    write(side, 'built/out.txt', 'n\n')
    write(side, 'nested/inner.txt', 'n\n')
    write(side / 'nested', '.git', 'gitdir: %s\n' % str(main / '.git').replace('\\', '/'))
    outside = tmp_path / 'outside'
    write(outside, 'named-outside.txt', 'n\n')
    junction(side / 'joined', outside)
    notes = [t.split(': ', 1)[1] for k, t in texts(diff(core, rid, tid, 'working'))
             if t.startswith('New file, not tracked yet')]
    assert sorted(notes) == ['deep/er/new.txt', 'new.txt']
    assert listed(core, rid).json()['new_files_counted'] is False
    assert by_name(core, rid)['side']['changed'] == 0


@pytest.mark.parametrize('line', ['[include]\n\tpath = %s\n', '  [IncludeIf "gitdir:x"]\npath=%s\n',
                                  '[core] [include] path = %s\n'])
def test_a_configuration_with_an_include_is_refused_before_git_starts(tmp_path, monkeypatch, line):
    from archeus.node.local import LocalNode
    main = repo(tmp_path / 'main')
    write(tmp_path / 'outside', 'inc.cfg', '[x]\n\ty = 1\n')
    with open(main / '.git' / 'config', 'a', encoding='utf-8') as f:
        f.write(line % str(tmp_path / 'outside' / 'inc.cfg').replace('\\', '/'))
    ran = []
    real = subprocess.run
    monkeypatch.setattr(subprocess, 'run', lambda argv, *a, **kw: (ran.append(argv),
                                                                   real(argv, *a, **kw))[1])
    pair = (str(main / '.git'),) * 2
    assert LocalNode.tree_session(str(main), lambda ask: ask(['status']), timeout=8,
                                  deadline=time.monotonic() + 8, expect=pair) is None
    # only git's own parser reads the file, as a plain file: nothing loads it as a repository's
    assert all('--file' in a and '--no-includes' in a for a in ran
               if 'rev-parse' in a or 'config' in a)


def test_a_repository_with_alternates_is_refused(core, tmp_path):
    main, side, rid, tid = side_of(core, tmp_path)
    other = repo(tmp_path / 'other', {'theirs.txt': 't\n'})
    write(main / '.git' / 'objects' / 'info', 'alternates',
          '"%s"\n' % str(other / '.git' / 'objects').replace('\\', '/'))
    assert listed(core, rid).json()['status'] == 'alternates'
    assert diff(core, rid, tid, 'working').json()['status'] == 'alternates'


def gitlink(where, sha):
    git(where, 'update-index', '--add', '--cacheinfo', '160000,%s,mod' % sha)


def test_a_submodule_pointer_change_is_shown(core, tmp_path):
    main = repo(tmp_path / 'main')
    gitlink(main, '1' * 40)
    git(main, 'commit', '-qm', 'mod')
    side = tree(main, 'side')
    gitlink(side, '2' * 40)
    git(side, 'commit', '-qm', 'two')
    gitlink(side, '3' * 40)
    rid = register(core, main)
    got = by_name(core, rid)['side']
    assert got['changed'] == 1
    staged, branch = diff(core, rid, got['id'], 'staged'), diff(core, rid, got['id'], 'branch')
    assert ('add', 'Subproject commit ' + '3' * 40) in texts(staged)
    assert ('add', 'Subproject commit ' + '2' * 40) in texts(branch)
    assert ('note', 'Submodules are not compared here.') in texts(
        diff(core, rid, got['id'], 'working'))


def test_a_change_of_mode_or_of_bytes_that_are_not_text_is_said(core, tmp_path):
    main, side, rid, tid = side_of(core, tmp_path, {'a.txt': 'x\n', 'run.sh': 'x\n'})
    (side / 'a.txt').write_bytes(b'x\xff\n')
    git(side, 'commit', '-qam', 'one')
    (side / 'a.txt').write_bytes(b'x\xfe\n')
    git(side, 'add', 'a.txt')
    git(side, 'update-index', '--chmod=+x', 'run.sh')
    got = texts(diff(core, rid, tid, 'staged'))
    assert ('note', 'Only the file mode changed (100644 to 100755).') in got
    assert ('note', 'Bytes that are not UTF-8 text changed: the text reads the same.') in got
    assert ('note', 'No text changed.') not in got


def test_the_index_is_not_refreshed_by_a_comparison(core, tmp_path):
    main, side, rid, tid = side_of(core, tmp_path)
    os.utime(side / 'a.txt', (1, 1))              # stat-dirty, same content
    index = main / '.git' / 'worktrees' / 'side' / 'index'
    before = index.read_bytes()
    got = diff(core, rid, tid, 'working').json()
    assert got['status'] == 'ok' and got['lines'] == []
    assert index.read_bytes() == before


def test_every_git_process_of_a_list_gets_only_the_time_that_is_left(core, tmp_path,
                                                                    monkeypatch):
    from archeus.core.world import worktrees
    from claude_sessions import proc
    main, side, rid, tid = side_of(core, tmp_path)
    ends = []

    def noting(real):
        def call(argv, *a, **kw):
            if 'git' in os.path.basename(argv[0]).lower() and kw.get('timeout'):
                ends.append(time.monotonic() + kw['timeout'])
                time.sleep(0.2)                      # a slow repository
            return real(argv, *a, **kw)
        return call
    monkeypatch.setattr(subprocess, 'run', noting(subprocess.run))
    monkeypatch.setattr(proc, 'run_capped', noting(proc.run_capped))
    worktrees.listing('r', str(main), [], [], Homes())
    assert ends and max(ends) - min(ends) < 0.1          # one deadline for them all


def test_a_blank_context_line_is_kept_whatever_the_repository_says(core, tmp_path):
    main, side, rid, tid = side_of(core, tmp_path, {'a.txt': 'x\n\ny\n'})
    git(main, 'config', 'diff.suppressBlankEmpty', 'true')
    write(side, 'a.txt', 'x\n\nz\n')
    assert ('context', '') in texts(diff(core, rid, tid, 'working'))


def test_a_cut_status_is_said_in_the_comparison(core, tmp_path, monkeypatch):
    main, side, rid, tid = side_of(core, tmp_path)

    def cut(ask, workdir, args, *a, **kw):
        got = ask(args, *a, **kw)
        return (got[0], True) if args[0] == 'status' else got
    around(monkeypatch, cut)
    assert diff(core, rid, tid, 'working').json()['cut'] is True


def test_the_most_recently_used_worktrees_are_the_ones_listed(core, tmp_path, monkeypatch):
    from archeus.core.world import worktrees
    main = repo(tmp_path / 'main')
    for name in ('aaa', 'bbb', 'zzz'):
        tree(main, name)
    for name in ('aaa', 'bbb'):
        os.utime(main / '.git' / 'worktrees' / name / 'index', (1, 1))
    monkeypatch.setattr(worktrees, 'TREES', 2)
    got = listed(core, register(core, main)).json()
    assert [t['name'] for t in got['trees']] == ['main', 'zzz'] and got['trees_cut'] is True


def test_ahead_and_behind_are_counted_against_main(core, tmp_path):
    main, side, rid, tid = side_of(core, tmp_path)
    write(side, 'a.txt', 'side\n')
    git(side, 'commit', '-qam', 's')
    for n in ('1', '2'):
        write(main, 'm' + n, 'x\n')
        git(main, 'add', '-A')
        git(main, 'commit', '-qm', n)
    got = by_name(core, rid)['side']
    assert (got['ahead'], got['behind']) == (1, 2)


def test_a_secret_in_a_branch_or_a_shared_file_name_is_masked(core, tmp_path):
    main = repo(tmp_path / 'main', {SECRET: 'x\n'})
    for name in ('one', 'two'):
        write(tree(main, name), SECRET, name + '\n')
    git(main.parent / 'one', 'checkout', '-qb', SECRET)
    got = listed(core, register(core, main))
    assert got.json()['overlaps'] and SECRET[14:30] not in body(got)


def test_a_conflicted_file_and_a_branch_with_no_commit_are_said(core, tmp_path):
    main, side, rid, tid = side_of(core, tmp_path)
    write(side, 'a.txt', 'side\n')
    git(side, 'commit', '-qam', 's')
    write(main, 'a.txt', 'main\n')
    git(main, 'commit', '-qam', 'm')
    with pytest.raises(subprocess.CalledProcessError):
        git(side, 'merge', 'main')
    assert ('note', 'In a merge conflict: a.txt') in texts(diff(core, rid, tid, 'working'))
    tree(main, 'fresh', '--orphan', '-b', 'fresh')
    assert diff(core, rid, by_name(core, rid)['fresh']['id'], 'branch').json()['status'] == 'unborn'


def test_the_file_the_patch_was_cut_in_is_not_drawn(core, tmp_path, monkeypatch):
    from archeus.core.world import worktrees
    main, side, rid, tid = side_of(core, tmp_path, {'a.txt': 'x\n', 'b.txt': 'x\n'})
    write(side, 'a.txt', 'y\n')
    write(side, 'b.txt', ''.join('line %d\n' % n for n in range(200)))
    monkeypatch.setattr(worktrees, 'DIFF_READ', 700)
    got = diff(core, rid, tid, 'working').json()
    assert got['cut'] is True and got['files_omitted'] == 1
    assert 'b.txt' not in json.dumps(got['lines'])


def test_an_ended_execution_and_an_archived_or_deleted_session_are_not_named(monkeypatch):
    from types import SimpleNamespace as S

    from archeus.core.domain import entities, states
    from archeus.core.world import worktrees
    from archeus.infra.db import rows
    ended = states.terminal('execution')
    execs = {st: [S(entity=S(workdir='w', id=st, mission_id='m', state=st))]
             for st in states.states('execution')}
    sess = [S(entity=S(cwd='w', id=i, state='OPEN', title='', deleted_at=d, archived_at=a))
            for i, d, a in (('open', None, None), ('gone', 1, None), ('old', None, 1))]
    monkeypatch.setattr(rows, 'get', lambda *a: S(entity=S(path='p')))
    monkeypatch.setattr(rows, 'where', lambda conn, kind, **kw: sess
                        if kind is entities.Session else execs[kw['state']])
    _path, live, open_ = worktrees.recorded(None, 'r')
    assert sorted(w['id'] for _, w in live) == sorted(set(execs) - set(ended))
    assert [w['id'] for _, w in open_] == ['open']


def test_a_comparison_names_its_files_and_the_commit_it_stands_on(core, tmp_path):
    main = repo(tmp_path / 'main', {'a.txt': 'x\n', 'gone.txt': 'g\n', 'run.sh': 'x\n'})
    gitlink(main, '1' * 40)
    git(main, 'commit', '-qm', 'mod')
    side = tree(main, 'side')
    rid = register(core, main)
    write(side, 'a.txt', 'y\n')
    write(side, 'added.txt', 'n\n')
    (side / 'bin').write_bytes(b'\0\1')
    git(side, 'add', 'a.txt', 'added.txt', 'bin')
    git(side, 'rm', '-q', 'gone.txt')
    git(side, 'update-index', '--chmod=+x', 'run.sh')
    gitlink(side, '2' * 40)
    write(side, SECRET, 'u\n')
    head = git(side, 'rev-parse', 'HEAD')[:8]
    tid = by_name(core, rid)['side']['id']
    got = {of: diff(core, rid, tid, of).json() for of in ('working', 'staged', 'branch')}
    assert {of: x['head'] for of, x in got.items()} == dict.fromkeys(got, head)
    assert {f['name']: (f['kind'], f['shown']) for f in got['staged']['files']} == {
        'a.txt': ('changed', True), 'added.txt': ('new', True), 'gone.txt': ('deleted', True),
        'bin': ('not_text', False), 'run.sh': ('mode', False), 'mod': ('submodule', True)}
    working = got['working']['files']
    assert [(f['kind'], f['shown']) for f in working if f['kind'] == 'untracked'] == [
        ('untracked', False)]
    assert SECRET[14:30] not in json.dumps(got['working'])
    assert got['branch']['files'] == []
    main_id = by_name(core, rid)['main']['id']
    assert diff(core, rid, main_id, 'branch').json()['head'] == git(main, 'rev-parse', 'HEAD')[:8]
    tree(main, 'fresh', '--orphan', '-b', 'fresh')
    fresh = diff(core, rid, by_name(core, rid)['fresh']['id'], 'branch').json()
    assert (fresh['status'], fresh['head'], fresh['files']) == ('unborn', '', [])


def test_the_files_of_a_comparison_are_bounded_as_its_text_is(core, tmp_path, monkeypatch):
    from archeus.core.world import worktrees
    main, side, rid, tid = side_of(core, tmp_path, {'a.txt': 'x\n', 'b.txt': 'x\n'})
    write(side, 'a.txt', 'y\n')
    write(side, 'b.txt', 'y\n')
    monkeypatch.setattr(worktrees, 'DIFF_SHOWN', 4)
    assert [(f['name'], f['shown']) for f in diff(core, rid, tid, 'working').json()['files']] == [
        ('a.txt', True), ('b.txt', False)]
    monkeypatch.setattr(worktrees, 'DIFF_FILES', 1)
    got = diff(core, rid, tid, 'working').json()
    assert [f['name'] for f in got['files']] == ['a.txt'] and got['files_omitted'] == 1


def rename_in_index(index, old, new):
    """An index name no git command would write: patched in the bytes, checksum redone."""
    data = index.read_bytes()[:-20]
    assert len(old) == len(new) and data.count(old.encode()) == 1
    data = data.replace(old.encode(), new.encode())
    index.write_bytes(data + hashlib.sha1(data).digest())


@pytest.mark.parametrize('form', ['relative', 'drive'])
def test_a_name_in_the_index_that_leads_out_is_not_looked_at(core, tmp_path, form):
    main, side, rid, tid = side_of(core, tmp_path)
    write(tmp_path / 'outside', 'f', 'content from outside\n')
    bad = '..\\outside\\f' if form == 'relative' else str(tmp_path / 'outside' / 'f').replace('\\', '/')
    if form == 'relative':
        bad = 'sub\\..\\' + bad
    held = 'P' * len(bad)
    if len(held) > 200:
        pytest.skip('the temporary folder is too deep to name a file of this length')
    write(side, held, 'x\n')
    git(side, 'add', held)
    rename_in_index(main / '.git' / 'worktrees' / 'side' / 'index', held, bad)
    got, shown = listed(core, rid), diff(core, rid, tid, 'working')
    for of in ('staged', 'branch'):
        assert 'from outside' not in body(diff(core, rid, tid, of))
    assert 'from outside' not in body(got, shown)
    assert shown.json()['status'] == 'unreadable'
    assert by_name(core, rid)['side']['state'] == 'unreadable'
