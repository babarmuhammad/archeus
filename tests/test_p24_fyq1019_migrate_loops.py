"""A stale loop line the sweep rescheduled is dropped even when it lacks the --loop-run marker (T-2536 F2)."""
from types import SimpleNamespace

from claude_sessions import loops, migrate, proc

OLD_LINE = '15 * * * * archeus run-loop abc123 %sabc123' % migrate.OLD_TASK_PREFIX


def test_a_rescheduled_loop_line_without_the_loop_run_marker_is_dropped(monkeypatch, tmp_path):
    table = {'lines': [OLD_LINE]}
    writes = []

    def run(argv, stdin=None, **kw):
        if argv[:2] == ['crontab', '-l']:
            return SimpleNamespace(stdout='\n'.join(table['lines']) + '\n', returncode=0)
        writes.append(stdin)
        table['lines'] = stdin.splitlines()
        return SimpleNamespace(stdout='', returncode=0)

    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'run', run)
    monkeypatch.setattr(loops, '_load', lambda cfgdir=None: [{'id': 'abc123', 'interval': '15m'}])
    monkeypatch.setattr(loops, 'schedule', lambda *a, **k: (True, 'ok'))
    migrate._sweep_loops(str(tmp_path), [], [])
    assert writes and OLD_LINE not in writes[0]
