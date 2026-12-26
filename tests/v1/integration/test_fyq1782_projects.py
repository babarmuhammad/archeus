"""Inventory row 32: a person hides a project (a view choice, nothing else) and gets
suggestions of the folders on the computer Core runs on, never of files or a network."""
import os
import subprocess

import pytest

from archeus.core import engine, ports, runtime
from archeus.core.domain import entities, ids
from v1.judge.http import TempCore

from v1.integration.test_execution_http import _observe_token, _post, _wait
from v1.integration.test_sessions_http import core  # noqa: F401


def _project(tc, root, name='One'):
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    r = _post(tc, '/v1/projects', {'name': name, 'root_paths': [str(root)]})
    assert r.status == 200, r.body
    return r.json()['project']['id']


def _hide(tc, pid, hidden=True, token=None):
    return _post(tc, '/v1/projects/%s/hide' % pid, {'hidden': hidden}, token=token)


def _folders(tc, text, **kw):
    from urllib.parse import urlencode
    return tc.http('GET', '/v1/folders?' + urlencode({'text': text}), **kw)


def _device_token(tc, scopes):
    code = tc.http('POST', '/v1/devices/launch/code', body={'scopes': scopes}).json()['code']
    return tc.http('POST', '/v1/devices/launch/redeem',
                   body={'code': code, 'platform': 'web'}).json()['token']


def test_hiding_marks_the_project_and_changes_nothing_else(core, tmp_path):
    pid = _project(core, tmp_path / 'a')
    before = core.http('GET', '/v1/projects/%s' % pid).json()
    assert before['hidden_at'] is None
    got = _hide(core, pid)
    assert got.status == 200, got.body
    assert got.json()['hidden_at'] and got.json()['state'] == 'ACTIVE'
    listed = core.http('GET', '/v1/projects').json()['projects']
    assert [p['id'] for p in listed] == [pid] and listed[0]['hidden_at']
    assert core.http('GET', '/v1/search?q=One').json()['projects'] == []
    assert _hide(core, pid).json()['hidden_at'] == got.json()['hidden_at']
    assert _hide(core, pid, False).json()['hidden_at'] is None
    assert [p['id'] for p in core.http('GET', '/v1/search?q=One').json()['projects']] == [pid]
    types = [e['type'] for e in core.client().events(0)]
    assert types.count('project.hidden') == 2
    assert _post(core, '/v1/projects/%s/hide' % pid, {}).status == 400
    assert _hide(core, ids.new_id('project')).status == 404


def test_hiding_needs_control(core, tmp_path):
    pid = _project(core, tmp_path / 'a')
    assert _hide(core, pid, token=_observe_token(core)).status == 403
    assert _hide(core, pid, token=_device_token(core, ['observe', 'control'])).status == 200


def test_what_needs_the_person_is_the_same_with_the_project_hidden(archeus_home, tmp_path):
    deploy = dict(engine.SKELETON_PLAN, tasks=[dict(engine.SKELETON_PLAN['tasks'][0],
                                                    action_classes=['deploy'])])
    tc = TempCore(archeus_home, ports=runtime.Ports(brain=ports.FixedPlanBrain(deploy))).start()
    try:
        pid = _project(tc, tmp_path / 'a')
        r = _post(tc, '/v1/missions', {'title': 'T', 'objective': 'o', 'project_id': pid})
        assert r.status == 200, r.body

        def seen():
            return [(i['kind'], i['ref']['id'], i['state'])
                    for i in tc.http('GET', '/v1/attention').json()['items']]
        before = _wait(seen, 'something that needs the person')
        assert _hide(tc, pid).status == 200
        assert seen() == before
    finally:
        tc.stop(kill=True)


def test_a_row_stored_before_the_flag_reads_as_not_hidden():
    from archeus.infra.db import rows
    pid = ids.new_id('project')
    body = '{"id": "%s", "workspace_id": "%s", "name": "old", "root_paths": [], "state": "ACTIVE"}'
    at = '2026-01-01T00:00:00+00:00'
    record = {'body': body % (pid, ids.GLOBAL_WORKSPACE), 'version': 1,
              'created_at': at, 'updated_at': at, 'created_by': 'x', 'updated_by': 'x'}
    assert rows.decode(entities.Project, record).entity.hidden_at is None


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / 'tree'
    for d in ('alpha', 'Alps', 'beta'):
        (root / d).mkdir(parents=True)
    (root / 'alfile.txt').write_text('x')
    return root


def test_suggestions_are_folders_only(core, tree):
    got = _folders(core, str(tree / 'al'))
    assert got.status == 200, got.body
    assert got.json()['dirs'] == [str(tree / 'alpha'), str(tree / 'Alps')]
    assert got.json() == dict(got.json(), more=0, exists=False, reason=None, cut=False)
    whole = _folders(core, str(tree)).json()
    assert whole['exists'] is True
    assert sorted(os.path.basename(d) for d in whole['dirs']) == ['Alps', 'alpha', 'beta']
    assert 'alfile' not in str(whole)


def test_a_suggestion_read_is_neither_logged_nor_put_in_an_event(core, tree, caplog):
    events = len(core.client().events(0))
    with caplog.at_level('DEBUG'):
        assert _folders(core, str(tree / 'al')).json()['dirs']
        # the server writes its line after it has answered
        _wait(lambda: 'GET /v1/folders' in caplog.text, 'the request to be logged')
    assert 'alpha' not in caplog.text.lower() and 'text=' not in caplog.text
    assert len(core.client().events(0)) == events


def test_a_long_list_is_cut_and_says_how_many_more(core, tmp_path):
    for i in range(15):
        (tmp_path / 'many' / ('d%02d' % i)).mkdir(parents=True)
    got = _folders(core, str(tmp_path / 'many') + os.sep).json()
    assert len(got['dirs']) == 12 and got['more'] == 3 and got['cut'] is False


def test_the_entries_looked_at_are_bounded(tree, monkeypatch):
    from archeus.infra import folders
    monkeypatch.setattr(folders, 'LOOK', 1)
    assert folders.suggest(str(tree) + os.sep)['cut'] is True


def test_an_empty_text_answers_the_home_folder_and_the_drives(monkeypatch):
    from archeus.infra import folders
    home = os.path.abspath(os.sep + 'pinned-home')
    monkeypatch.setattr(folders, '_home', lambda: home)
    monkeypatch.setattr(folders, 'drive_roots', lambda *a: ['Q:\\'])
    assert folders.suggest('  ')['dirs'] == [home] + (['Q:\\'] if os.name == 'nt' else [])


@pytest.mark.parametrize('text', [
    '\\\\server\\share', '//host/x', '\\/host/x', '\\\\?\\C:\\x', '\\\\.\\pipe\\x',
    '\\??\\C:\\x', 'relative', '.', 'a\x00b'] + (
    ['C:x', '\\rooted', 'C:\\x\\NUL', 'C:\\com1.txt\\a'] if os.name == 'nt' else []))
def test_a_network_device_or_partial_path_is_refused_without_touching_it(text, monkeypatch):
    from archeus.infra import folders

    def touched(*a, **k):
        raise AssertionError('the disk was touched: %r' % (a,))
    for name in ('lstat', 'stat', 'scandir', 'listdir', 'readlink'):
        monkeypatch.setattr(folders.os, name, touched)
    got = folders.suggest(text)
    assert got['dirs'] == [] and got['reason'] and got['exists'] is False


@pytest.mark.skipif(os.name != 'nt', reason='drive letters are Windows')
def test_a_mapped_network_drive_is_refused_without_touching_it(monkeypatch):
    from archeus.infra import folders
    monkeypatch.setattr(folders, '_remote', lambda _drive: True)
    for name in ('lstat', 'stat', 'scandir'):
        monkeypatch.setattr(folders.os, name, lambda *a, **k: pytest.fail('touched'))
    assert folders.suggest('Q:\\x')['reason']


def test_a_link_to_a_network_address_is_not_followed(tree, monkeypatch):
    from archeus.infra import folders
    link = tree / 'alink'
    if os.name == 'nt':
        import _winapi                   # a junction needs no privilege
        _winapi.CreateJunction(str(tree / 'beta'), str(link))
    else:
        link.symlink_to(tree / 'beta', target_is_directory=True)
    real = os.readlink
    monkeypatch.setattr(folders.os, 'readlink',
                        lambda p: '\\\\server\\share' if str(p) == str(link) else real(p))
    assert str(link) not in folders.suggest(str(tree / 'al'))['dirs']
    for typed in (str(link), str(link) + os.sep, str(link / 'x')):
        got = folders.suggest(typed)
        assert got['dirs'] == [] and got['reason'] == folders.NETWORK


@pytest.mark.skipif(os.name != 'nt', reason='Windows spellings')
@pytest.mark.parametrize('target,why', [
    ('\\\\?\\UNC\\h\\s', 'NETWORK'), ('\\\\?\\Global\\UNC\\h\\s', 'NETWORK'),
    ('\\\\?\\GLOBALROOT\\Device\\Mup\\h\\s', 'NETWORK'), ('\\\\?\\pipe\\x', 'NETWORK'),
    ('\\??\\GLOBALROOT\\Device\\Mup\\h\\s', 'NETWORK'), ('\\\\.\\pipe\\x', 'NETWORK'),
    ('Volume{x\\..\\..\\far', 'NETWORK'),
    ('\\\\?\\C:\\there', None), ('\\??\\C:\\there', None),
    ('\\\\?\\Volume{01234567-89ab-cdef-0123-456789abcdef}\\', None)])
def test_only_a_local_target_has_its_prefix_taken_off(monkeypatch, target, why):
    # nothing here touches a disk or a network: the two calls that would are replaced
    import types
    from archeus.infra import folders
    links = {'C:\\a\\link': target, 'C:\\far': '\\\\h\\s'}

    def lstat(p):
        return types.SimpleNamespace(st_mode=0, st_file_attributes=0x400 if str(p) in links else 0)
    monkeypatch.setattr(folders, '_remote', lambda drive: False)
    monkeypatch.setattr(folders.os, 'lstat', lstat)
    monkeypatch.setattr(folders.os, 'readlink', lambda p: links[str(p)])
    assert folders._leads_away('C:\\a\\link\\x') == (why and getattr(folders, why))


def test_an_unreadable_folder_says_so(core, tree, monkeypatch):
    from archeus.infra import folders

    def denied(_path):
        raise PermissionError('denied')
    monkeypatch.setattr(folders.os, 'scandir', denied)
    got = _folders(core, str(tree) + os.sep).json()
    assert got['dirs'] == [] and 'cannot be read' in got['reason']


def test_without_admin_no_suggestion_is_given(core, tree):
    token = _device_token(core, ['observe', 'control'])
    got = _folders(core, str(tree), token=token)
    assert got.status == 403 and got.json()['detail']['scope'] == 'admin'
