"""Inventory row 47, first half: a repository's worktrees listed and compared. Read-only,
`control`, masked and bounded."""

import builtins
import json
import os
import subprocess
import sys

import pytest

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
    write(tree(main, 'loose', '--detach'), 'new.txt', 'n\n')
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


def test_a_worktree_on_a_network_path_is_named_and_never_touched(core, tmp_path, monkeypatch):
    main = repo(tmp_path / 'main')
    tree(main, 'far')
    rid = register(core, main)
    (main / '.git' / 'worktrees' / 'far' / 'gitdir').write_text(
        '//fyq1791.invalid/share/far/.git\n', encoding='utf-8')
    touched = []

    def guard(real):
        def call(path, *a, **kw):
            if 'fyq1791.invalid' in str(path):
                touched.append(str(path))
                raise AssertionError('a network path was touched')
            return real(path, *a, **kw)
        return call
    for owner, name in ((os, 'stat'), (os, 'lstat'), (os, 'listdir'), (os, 'scandir'),
                        (os, 'readlink'), (builtins, 'open'), (subprocess, 'Popen'),
                        # some of these go to the system without passing through `os.stat`
                        (os.path, 'realpath'), (os.path, 'exists'), (os.path, 'lexists'),
                        (os.path, 'isdir'), (os.path, 'isfile'), (os.path, 'islink')):
        monkeypatch.setattr(owner, name, guard(getattr(owner, name)))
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
    from archeus.node.local import LocalNode
    main = repo(tmp_path / 'main', {'a.txt': 'x\n', 'b.txt': 'x\n'})
    side = tree(main, 'side')
    write(side, 'b.txt', 'content of b\n')
    rid = register(core, main)
    tid = by_name(core, rid)['side']['id']
    real = LocalNode.tree_git

    def saving(workdir, args, **kw):
        got = real(workdir, args, **kw)
        if 'diff' in args:                          # an agent saves a file after this answer
            write(side, 'a.txt', 'content of a\n')
        return got
    monkeypatch.setattr(LocalNode, 'tree_git', staticmethod(saving))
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
