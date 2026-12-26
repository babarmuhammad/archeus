"""fyq835: the POSIX crontab sweep must not close its gate when the second
crontab read gave no answer, and a startup-step failure must reach the log."""

import logging

import pytest

from claude_sessions import config as _c
from claude_sessions import loops, main as main_mod, migrate, proc


class _Res:
    def __init__(self, stdout='', returncode=0):
        self.stdout, self.returncode, self.stderr = stdout, returncode, ''


def test_sweep_keeps_the_gate_closed_when_the_crontab_reread_gives_no_answer(monkeypatch, tmp_path):
    line = '15 * * * * archeus --loop-run abc123 %sabc123' % migrate.OLD_TASK_PREFIX
    reads = []

    def run(argv, **kw):
        if argv[:2] == ['crontab', '-l']:
            reads.append(1)
            return _Res(line) if len(reads) == 1 else None
        return _Res()

    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'run', run)
    monkeypatch.setattr(loops, '_load', lambda cfgdir=None: [{'id': 'abc123', 'interval': '15m'}])
    monkeypatch.setattr(loops, 'schedule', lambda *a, **k: (True, 'scheduled'))
    fixed, failed = [], []
    migrate._sweep_loops(str(tmp_path), fixed, failed)
    assert failed, 'the crontab was not re-read and the sweep reported nothing'


def test_a_startup_step_failure_is_logged(monkeypatch, tmp_path, caplog):
    from harness import Sandbox
    Sandbox(monkeypatch, tmp_path)

    def boom():
        raise RuntimeError('startup step boom')

    class Stop(Exception):
        pass

    def stop(*a, **k):
        raise Stop()

    monkeypatch.setattr(migrate, 'pending', boom)
    monkeypatch.setattr(main_mod, 'pause', stop)
    with caplog.at_level(logging.ERROR, logger='archeus'):
        with pytest.raises(Stop):
            main_mod.run()
    assert any(r.exc_info and 'startup step boom' in str(r.exc_info[1]) for r in caplog.records)
