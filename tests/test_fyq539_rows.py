"""fyq539 rows (triage r60-a, Qwen reviews T-2387..T-2392): latch lock takeover that
deletes a live lock, server_close that skips the background stops when the job cancel
raises, pairing codes spent on an over-long name, POSIX loop sweep matching loop 1 on
loop 12's line, the crontab rewrite running under the cron lock, and indexnow submit
letting an HTTP protocol error escape.

Every probe is faked: no crontab is touched, no process is killed, the Archeus home is
a temp directory."""

import os
import threading
from types import SimpleNamespace

import pytest

from claude_sessions import loops, proc


@pytest.fixture(autouse=True)
def _isolated_homes(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


def _res(rc=0, out='', err=''):
    return SimpleNamespace(returncode=rc, stdout=out, stderr=err)


# ── 2389-F2: a takeover whose claim age cannot be read puts the live lock back ──

def test_fyq539_latch_takeover_restores_lock_when_claim_age_is_unreadable(tmp_path, monkeypatch):
    from claude_sessions import quota
    latch = str(tmp_path / 'archeus-limits.json')
    lock = latch + '.lock'
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    with open(lock, 'w') as f:
        f.write('holder')
    os.utime(lock, (0, 0))
    real_getmtime = os.path.getmtime

    def getmtime(path):
        if '.lock.' in os.path.basename(str(path)):
            raise OSError(5, 'cannot stat')
        return real_getmtime(path)

    monkeypatch.setattr(os.path, 'getmtime', getmtime)
    quota._take_stale_latch_lock(lock)
    with open(lock) as f:
        assert f.read() == 'holder'


# ── 2390-3: server_close still stops the background loops when the job cancel raises ──

def test_fyq539_server_close_stops_background_loops_when_cancel_raises(monkeypatch):
    from claude_sessions import gui, gui_api, usage
    stopped = []

    def boom():
        raise RuntimeError('cancel failed')

    monkeypatch.setattr(gui_api, 'cancel_running_jobs', boom)
    monkeypatch.setattr(gui_api, 'stop_auto_memory_scheduler', lambda: stopped.append('memory'))
    monkeypatch.setattr(usage, 'stop_background', lambda: stopped.append('usage'))
    monkeypatch.setattr(gui.ThreadingHTTPServer, 'server_close', lambda self: None)
    gui._Server.server_close(object.__new__(gui._Server))
    assert stopped == ['memory', 'usage']


# ── 2387-1: an over-long name is refused before a pairing code is spent ──

def _pair_req(body, scopes):
    from archeus.api import auth
    return SimpleNamespace(
        body=body, principal={'principal_id': 'p', 'device_id': 'd', 'scopes': auth.SCOPES},
        api=SimpleNamespace(pairing=SimpleNamespace(
            mint=lambda grant: calls.append(('mint', grant)) or 'CODE',
            redeem=lambda code, peer=None: calls.append(('redeem', code))),
            origin=SimpleNamespace(remote=None)))


calls = []


def test_fyq539_pair_start_refuses_an_over_long_host_label_before_minting(monkeypatch):
    from archeus.api import routes
    from archeus.api.schemas import Invalid
    monkeypatch.setattr(routes, '_loopback', lambda req: None)
    calls.clear()
    with pytest.raises(Invalid):
        routes.pair_start(_pair_req({'host_label': 'h' * 201}, None))
    assert calls == []


def test_fyq539_pair_redeem_refuses_an_over_long_name_before_spending_the_code(monkeypatch):
    from archeus.api import routes
    from archeus.api.schemas import Invalid
    calls.clear()
    with pytest.raises(Invalid):
        routes.pair_redeem(_pair_req({'code': 'CODE', 'name': 'n' * 201}, None))
    assert calls == []


# ── 2392-4 / 2392-1: the POSIX loop sweep ──

class _Cron:
    def __init__(self, text='', read_rc=0, read_err=''):
        self.text = text
        self.read_rc = read_rc
        self.read_err = read_err
        self.lock_free_during_write = None

    def run(self, args, **kw):
        if args[:2] == ['crontab', '-l']:
            if self.read_rc:
                return _res(self.read_rc, '', self.read_err)
            if not self.text:
                return _res(1, '', 'no crontab for user')
            return _res(0, self.text, '')
        if args[:2] == ['crontab', '-']:
            seen = []
            t = threading.Thread(target=lambda: seen.append(loops._CRON_LOCK.acquire(timeout=0.2)))
            t.start()
            t.join()
            if seen and seen[0]:
                loops._CRON_LOCK.release()
            self.lock_free_during_write = seen[0] if seen else None
            self.text = kw.get('stdin') or ''
            return _res(0)
        raise AssertionError(args)


def _posix(monkeypatch, cron):
    monkeypatch.setattr(loops.proc, 'WINDOWS', False)
    monkeypatch.setattr(loops.proc, 'run', cron.run)


def _tag_lines(text):
    return [ln for ln in text.splitlines() if ln.rstrip().endswith('# ' + loops.task_name('1'))]


def test_fyq539_sweep_does_not_schedule_loop_1_for_loop_12s_old_line(tmp_path, monkeypatch):
    from claude_sessions import migrate
    loops._save([{'id': '1', 'kind': 'session', 'interval': '5m'}], str(tmp_path))
    old12 = '*/5 * * * * x # %s12' % migrate.OLD_TASK_PREFIX
    cron = _Cron(old12 + '\n')
    _posix(monkeypatch, cron)
    fixed, failed = [], []
    migrate._sweep_loops(str(tmp_path), fixed, failed)
    assert _tag_lines(cron.text) == [], cron.text


# ── 2392-8: the crontab rewrite holds the cron lock ──

def test_fyq539_sweep_rewrites_the_crontab_under_the_cron_lock(tmp_path, monkeypatch):
    from claude_sessions import migrate
    loops._save([{'id': '1', 'kind': 'session', 'interval': '5m'}], str(tmp_path))
    cron = _Cron('*/5 * * * * x # %s1\n' % migrate.OLD_TASK_PREFIX)
    _posix(monkeypatch, cron)
    migrate._sweep_loops(str(tmp_path), [], [])
    assert cron.lock_free_during_write is False


# ── 2390-4: a submit that fails with an HTTP protocol error is reported, not raised ──

def test_fyq539_indexnow_submit_protocol_error_is_reported_not_raised(monkeypatch, capsys):
    import http.client
    import importlib.util
    from pathlib import Path
    tools = Path(__file__).resolve().parents[1] / 'tools'
    spec = importlib.util.spec_from_file_location('indexnow', tools / 'indexnow.py')
    indexnow = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(indexnow)
    monkeypatch.setattr(indexnow, 'HOSTS', ('h.example',))
    monkeypatch.setattr(indexnow, 'key_is_served', lambda host: True)
    monkeypatch.setattr(indexnow, 'urls_for', lambda host: ['https://h.example/a'])

    def submit(host, urls):
        raise http.client.BadStatusLine('garbled')

    monkeypatch.setattr(indexnow, 'submit', submit)
    assert indexnow.main(['--submit']) == 1
    assert 'FAILED' in capsys.readouterr().out


def test_fyq1078_sweep_logs_when_the_crontab_cannot_be_read(tmp_path, monkeypatch, caplog):
    import logging
    from claude_sessions import migrate
    loops._save([{'id': '1', 'kind': 'session', 'interval': '5m'}], str(tmp_path))
    monkeypatch.setattr(loops.proc, 'WINDOWS', False)
    monkeypatch.setattr(loops.proc, 'run', lambda args, **kw: None)
    failed = []
    with caplog.at_level(logging.WARNING):
        migrate._sweep_loops(str(tmp_path), [], failed)
    assert failed == []
    assert any('crontab' in r.getMessage() for r in caplog.records)
