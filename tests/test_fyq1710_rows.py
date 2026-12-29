"""Five low-severity rows: a read connection parked during close, whole-blob hashing,
a SIGTERM inside the TUI teardown, an expiry of 0, and a routing side never judged."""

import contextlib
import functools
import io
import json
import sqlite3
import sys
import types

import pytest

from archeus.cli.tui import app as tui_app
from archeus.infra.artifacts import store
from archeus.infra.db import Database
from claude_sessions import loops, render, term
from tools import verify_model_routing as V


def test_a_connection_parked_while_the_database_closes_is_closed(tmp_path, monkeypatch):
    db = Database.open(str(tmp_path / 'a.db'))
    put = db._idle.put_nowait

    def close_first(conn):
        db.close()
        put(conn)

    monkeypatch.setattr(db._idle, 'put_nowait', close_first)
    with db.read() as conn:
        pass
    assert db._idle.empty()
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute('SELECT 1')


def test_a_blob_is_checked_without_reading_it_whole(tmp_path, monkeypatch):
    data = b'x' * (3 << 20)
    sha = store.put(data, str(tmp_path))
    sizes = []

    class Spy(io.FileIO):
        def read(self, size=-1):
            sizes.append(size)
            return super().read(size)

    monkeypatch.setattr(store, 'open', lambda path, mode: Spy(path), raising=False)
    assert store.intact(sha, str(tmp_path))
    assert sizes and all(0 < n <= 1 << 20 for n in sizes), sizes


def test_a_sigterm_at_the_start_of_the_teardown_still_restores_the_terminal(monkeypatch):
    monkeypatch.setattr(tui_app.sys, 'platform', 'linux')
    handlers, done = {}, []

    def install(num, handler):
        previous, handlers[num] = handlers.get(num), handler
        return previous

    sig = types.SimpleNamespace(SIGTERM=15, SIG_DFL='DFL', signal=install)
    real = functools.partial(tui_app._sigterm_quits, sig)

    @contextlib.contextmanager
    def term_before_quiet():
        with real() as quiet:
            def late():
                handlers[15](15, None)      # delivered before quiet() took effect
                quiet()
            yield late

    monkeypatch.setattr(tui_app, '_sigterm_quits', term_before_quiet)
    monkeypatch.setattr(render, 'screen_init', lambda: None)
    monkeypatch.setattr(render, 'screen_restore', lambda: done.append('screen'))
    monkeypatch.setattr(term, 'restore', lambda: done.append('term'))
    stream = types.SimpleNamespace(start=lambda: None, stop=lambda: done.append('stream'))
    app = types.SimpleNamespace(stream=stream, quit=True, size=lambda: (80, 24))
    with pytest.raises(SystemExit) as e:
        tui_app.run(app, live=True)
    assert e.value.code == 128 + 15
    assert done == ['stream', 'screen', 'term']


def test_an_expiry_of_zero_is_expired_and_no_expiry_still_runs(monkeypatch):
    rows = [{'id': 'zero', 'kind': 'schedule', 'expires': 0},
            {'id': 'open', 'kind': 'schedule', 'perm': 'auto', 'name': 'n'}]
    ran = []
    monkeypatch.setattr(loops, '_load', lambda cfgdir=None: rows)
    monkeypatch.setattr(loops, '_unreadable', lambda cfgdir=None: False)
    monkeypatch.setattr(loops, '_save', lambda r, cfgdir=None: True)
    monkeypatch.setattr(loops, 'unschedule', lambda loop_id: None)
    monkeypatch.setattr(loops, 'is_scheduled', lambda loop_id: False)
    monkeypatch.setattr(loops, 'write_journal_block', lambda row: None)
    monkeypatch.setattr(loops, '_run_claude',
                        lambda row: ran.append(row['id']) or ('', '', 0))
    listed = {r['id']: r['expired'] for r in loops.listing()}
    assert listed == {'zero': True, 'open': False}
    assert loops.run_once('zero') == 0
    assert loops.run_once('open') == 0
    assert ran == ['open'] and rows[0]['last_error'] == 'expired'


@pytest.mark.parametrize('silent_side, name', [(False, 'main'), (True, 'agent/skill')])
def test_a_side_with_turns_and_none_judged_fails(tmp_path, monkeypatch, capsys,
                                                 silent_side, name):
    models = {False: 'gpt-5', True: 'claude-sonnet-5'}
    models[silent_side] = '<synthetic>'
    path = tmp_path / 't.jsonl'
    path.write_text(''.join(json.dumps({'type': 'assistant', 'isSidechain': side,
                                        'message': {'model': model}}) + '\n'
                            for side, model in models.items()), encoding='utf-8')
    monkeypatch.setattr(sys, 'argv', ['verify', str(path)])
    with pytest.raises(SystemExit) as e:
        V.main()
    out = capsys.readouterr().out
    assert e.value.code == 1, out
    assert 'no %s turn was judged' % name in out
    assert 'RESULT: FAIL' in out
