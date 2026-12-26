"""A path, cwd or transcript_path is one line: refused on write, tolerated on a stored row."""

import contextlib

import pytest

from archeus.core.domain import entities, ids

WS = ids.new_id('workspace')
PRJ = ids.new_id('project')

CONTROLS = ['a\nb', 'a\rb', 'a\tb', 'a\x00b', 'a\x1bb', 'a\x7fb', 'a\x85b',
            'a\u2028b', 'a\u2029b']


def _repository(**kw):
    kw.setdefault('path', '/srv/app')
    kw.setdefault('path_key', '/srv/app')
    return entities.Repository(id=ids.new_id('repository'), workspace_id=WS,
                               project_id=PRJ, **kw)


def _session(**kw):
    kw.setdefault('harness_id', 'fake')
    kw.setdefault('workspace_id', WS)
    kw.setdefault('cwd', '/home/u/app')
    kw.setdefault('mode', 'manual')
    return entities.Session(id=ids.new_id('session'), **kw)


@contextlib.contextmanager
def _stored_row():
    """The STORED seam: True while rows.decode builds an entity from a stored row."""
    token = entities.STORED.set(True)
    try:
        yield
    finally:
        entities.STORED.reset(token)



@pytest.mark.parametrize('bad', CONTROLS, ids=[repr(c) for c in CONTROLS])
def test_a_repository_path_refuses_a_control_character_or_line_break(bad):
    with pytest.raises(ValueError):
        _repository(path='srv/' + bad)
    with pytest.raises(ValueError):
        _repository(path_key=bad)



@pytest.mark.parametrize('bad', CONTROLS, ids=[repr(c) for c in CONTROLS])
def test_a_session_cwd_and_transcript_path_refuse_a_control_character(bad):
    with pytest.raises(ValueError):
        _session(cwd=bad)
    with pytest.raises(ValueError):
        _session(transcript_path=bad)



def test_an_ordinary_path_and_a_windows_path_are_taken_unchanged():
    repo = _repository(path='C:\\work\\project', path_key='c:\\work\\project')
    assert repo.path == 'C:\\work\\project'
    assert repo.path_key == 'c:\\work\\project'
    spaced = _repository(path='/srv/a b', path_key='/srv/a b')
    assert spaced.path == '/srv/a b'
    ses = _session(cwd='/home/u/works dir', transcript_path='/tmp/t.jsonl')
    assert ses.cwd == '/home/u/works dir'
    assert ses.transcript_path == '/tmp/t.jsonl'



def test_an_old_row_is_still_readable():
    bad = 'a\nb'
    with _stored_row():
        repo = _repository(path='srv/' + bad, path_key=bad)
        assert repo.path == 'srv/a\nb'
        assert repo.path_key == 'a\nb'
        ses = _session(cwd=bad, transcript_path=bad)
        assert ses.cwd == 'a\nb'
        assert ses.transcript_path == 'a\nb'
    with pytest.raises(ValueError):
        _repository(path='srv/' + bad)
    with pytest.raises(ValueError):
        _repository(path_key=bad)
    with pytest.raises(ValueError):
        _session(cwd=bad)
    with pytest.raises(ValueError):
        _session(transcript_path=bad)



def test_the_two_lists_stay_the_shared_check_s_only_input():
    assert 'path' in entities.Repository._ONE_LINE
    assert 'path_key' in entities.Repository._ONE_LINE
    assert 'cwd' in entities.Session._ONE_LINE
    assert 'transcript_path' in entities.Session._ONE_LINE
    assert set(entities.Repository._ONE_LINE) == set(entities.Repository._WRITE_CAP)
    assert set(entities.Session._ONE_LINE) == set(entities.Session._WRITE_CAP)
    assert 'host_label' in entities.Device._ONE_LINE
    assert entities.Device._WRITE_CAP == entities.Device._ONE_LINE
