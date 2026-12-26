"""fyq913: a crontab that gives no answer on the first read must not be rewritten."""
from types import SimpleNamespace

from claude_sessions import loops, migrate, proc

LINE = '15 * * * * archeus --loop-run abc123 %sabc123' % migrate.OLD_TASK_PREFIX


def test_no_answer_on_first_read_rewrites_nothing(monkeypatch, tmp_path):
    reads, writes, schedules = [], [], []

    def run(argv, **kw):
        if argv[:2] == ['crontab', '-l']:
            reads.append(1)
            return None if len(reads) == 1 else SimpleNamespace(stdout=LINE + '\n', returncode=0)
        writes.append(argv)
        return SimpleNamespace(stdout='', returncode=0)

    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'run', run)
    monkeypatch.setattr(loops, '_load', lambda cfgdir=None: [{'id': 'abc123', 'interval': '15m'}])
    monkeypatch.setattr(loops, 'schedule', lambda *a, **k: schedules.append(a) or (True, 'ok'))
    fixed, failed = [], []
    migrate._sweep_loops(str(tmp_path), fixed, failed)
    assert writes == [] and schedules == []
    assert not fixed and not failed
