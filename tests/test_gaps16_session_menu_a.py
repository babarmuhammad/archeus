import os

from claude_sessions import session_menu
from claude_sessions import config as _c
from claude_sessions import status_hook
from claude_sessions.session_menu import (
    _sid_of, _move_session, _delete_session, _arch_of, _status_mark,
    palette_rows, key_groups, key_rows, _hints, _buckets)


def _row(key, bucket, blurb='blurb', scope='session'):
    return (key, key.upper(), scope, '', blurb, bucket)


def test_move_session_order_and_failure_stop(tmp_path, monkeypatch):
    live = tmp_path / 'live'
    arch = live / 'archived'
    live.mkdir()
    (live / 'abc.name').write_text('n', encoding='utf-8')
    (live / 'abc.jsonl').write_text('{}\n', encoding='utf-8')
    (live / 'abc').mkdir()
    calls = []

    def recorder(src, dst):
        calls.append(os.path.basename(src))
        if os.path.basename(src) == 'abc':
            raise OSError('boom')

    monkeypatch.setattr(session_menu.shutil, 'move', recorder)
    errs = _move_session(str(live), str(arch), 'abc')

    assert calls == ['abc.name', 'abc', 'abc.name']      # the sidecar is moved back
    assert errs == ['abc: boom']


def test_move_session_makedirs_failure_moves_nothing(tmp_path, monkeypatch):
    live = tmp_path / 'live'
    live.mkdir()
    (live / 'abc.jsonl').write_text('{}\n', encoding='utf-8')
    calls = []
    monkeypatch.setattr(session_menu.shutil, 'move',
                        lambda s, d: calls.append(s))

    def no_dir(path, exist_ok=False):
        raise OSError('no dir')

    monkeypatch.setattr(session_menu.os, 'makedirs', no_dir)
    errs = _move_session(str(live), str(tmp_path / 'arch'), 'abc')

    assert errs == ['no dir']
    assert calls == []


def test_move_session_existing_sid_dir_is_refused_not_nested(tmp_path):
    """When archived/<sid>/ already exists, shutil.move would nest the source inside
    it as dst/<sid>/<sid> and split the session. The destinations are checked first:
    nothing moves and the refusal is said."""
    live = tmp_path / 'live'
    arch = live / 'archived'
    (live / 'abc').mkdir(parents=True)
    (live / 'abc' / 'x.txt').write_text('x', encoding='utf-8')
    (live / 'abc.jsonl').write_text('{}\n', encoding='utf-8')
    (arch / 'abc').mkdir(parents=True)
    (arch / 'abc' / 'y.txt').write_text('y', encoding='utf-8')

    errs = _move_session(str(live), str(arch), 'abc')

    assert errs == ['abc: already in %s, nothing moved' % arch]
    assert (live / 'abc' / 'x.txt').exists()
    assert (live / 'abc.jsonl').exists()
    assert (arch / 'abc' / 'y.txt').exists()
    assert not (arch / 'abc' / 'abc').exists()


def test_delete_session_partial_failure(tmp_path, monkeypatch):
    (tmp_path / 'abc.name').write_text('n', encoding='utf-8')
    (tmp_path / 'abc.jsonl').write_text('{}\n', encoding='utf-8')
    sid_dir = tmp_path / 'abc'
    sid_dir.mkdir()
    (sid_dir / 'f.txt').write_text('f', encoding='utf-8')
    real_remove = os.remove

    def remove(path):
        if os.path.basename(path) == 'abc.jsonl':
            raise OSError('locked')
        real_remove(path)

    monkeypatch.setattr(session_menu.os, 'remove', remove)
    errs = _delete_session(str(tmp_path), 'abc')

    assert errs == ['abc.jsonl: locked', 'abc.jsonl: transcript still there']
    assert not (tmp_path / 'abc.name').exists()
    assert (tmp_path / 'abc.jsonl').exists()
    assert not sid_dir.exists()


def test_sid_of_forms():
    assert _sid_of('resume-named::abc::My name') == 'abc'
    assert _sid_of('resume-named::abc') == 'abc'
    assert _sid_of('resume:abc') == 'abc'
    assert _sid_of('') is None
    assert _sid_of(None) is None
    assert _sid_of('fork:abc') is None


def test_arch_of_empty_and_join(tmp_path):
    assert _arch_of('') is None
    assert _arch_of(None) is None
    assert _arch_of(str(tmp_path)) == os.path.join(str(tmp_path), 'archived')


def test_status_mark_states_and_unknown(monkeypatch):
    monkeypatch.setattr(_c, 'C_OK', '<ok>')
    monkeypatch.setattr(_c, 'C_WARN', '<warn>')
    monkeypatch.setattr(_c, 'C_DIM', '<dim>')
    monkeypatch.setattr(_c, 'C_RESET', '<r>')

    assert _status_mark(status_hook.WORKING) == '<ok>● working<r>'
    assert _status_mark(status_hook.NEEDS_INPUT) == '<warn>● needs input<r>'
    assert _status_mark(status_hook.IDLE) == '<dim>○ idle<r>'
    assert _status_mark('bogus') == ''


def test_palette_rows_skip_and_blank_blurb(monkeypatch):
    monkeypatch.setattr(session_menu, 'ACTIONS', [
        _row('a', 'B1'),
        _row('b', 'B1', blurb=''),
        _row('c', 'B2'),
        _row('d', 'B1'),
        _row('e', 'B2'),
    ])

    assert palette_rows() == [('blurb', 'a'), ('blurb', 'd'),
                              ('blurb', 'c'), ('blurb', 'e')]
    assert palette_rows(skip=('d',)) == [('blurb', 'a'),
                                         ('blurb', 'c'), ('blurb', 'e')]


def test_buckets_first_seen_order(monkeypatch):
    monkeypatch.setattr(session_menu, 'ACTIONS', [
        _row('a', 'X'), _row('b', 'Y'), _row('c', 'X'),
        _row('d', 'Z'), _row('e', 'Y'),
    ])

    assert _buckets() == ['X', 'Y', 'Z']


def test_key_groups_drop_empty_bucket(monkeypatch):
    monkeypatch.setattr(session_menu, 'ACTIONS', [
        _row('a', 'P', blurb='blurb a'),
        _row('b', 'Q', blurb=''),
        _row('c', 'P', blurb='blurb c'),
    ])

    assert key_groups() == [('P', [('a', 'blurb a'), ('c', 'blurb c')])]
    assert key_rows() == [('a', 'blurb a'), ('c', 'blurb c')]


def test_hints_shift_prefix_and_scope(monkeypatch):
    monkeypatch.setattr(session_menu, 'ACTIONS', [
        _row('v', 'S', scope='session'),
        _row('K', 'S', scope='session'),
        _row('L', 'S', scope='more'),
    ])

    assert _hints('session') == [('v', 'V'), ('⇧K', 'K')]
    assert _hints('more') == [('⇧L', 'L')]
    assert _hints('project') == []
