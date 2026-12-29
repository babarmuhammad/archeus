"""fyq1221: repair_commands leaves a foreign statusLine alone; crontab dedup drops a duplicate loop line."""
import io
import json
import os
from types import SimpleNamespace

from claude_sessions import loops, migrate, proc


def _settings(cfgdir, d):
    os.makedirs(str(cfgdir), exist_ok=True)
    path = os.path.join(str(cfgdir), 'settings.json')
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(json.dumps(d))
    return path


def _read(path):
    with io.open(path, encoding='utf-8') as f:
        return f.read()


def test_foreign_statusline_with_dead_script_path_is_left_byte_for_byte(tmp_path):
    cfg = str(tmp_path / 'acct')
    exe = str(tmp_path / 'oldvenv' / 'Scripts' / 'python.exe')
    dead = str(tmp_path / 'elsewhere' / 'claude_sessions' / 'statusline_cli.py')   # never created
    # a trailing argument makes it not our written shape, so hooks._is_ours (fullmatch) refuses it
    path = _settings(cfg, {'statusLine': {'type': 'command', 'command': '"%s" "%s" --theme dark' % (exe, dead)}})
    before = _read(path)

    moved, failed = migrate.repair_commands([cfg])

    assert (moved, failed) == ([], []), 'a foreign statusLine was treated as ours to repair'
    assert _read(path) == before, 'the foreign statusLine file was rewritten'


def test_duplicate_loop_id_with_one_refused_reschedule_drops_the_old_line(monkeypatch, tmp_path):
    line = '15 * * * * archeus --loop-run abc123 %sabc123' % migrate.OLD_TASK_PREFIX
    crontab = {'text': line + '\n'}

    def run(argv, stdin=None, **kw):
        if argv[:2] == ['crontab', '-l']:
            return SimpleNamespace(stdout=crontab['text'], returncode=0)
        crontab['text'] = stdin
        return SimpleNamespace(stdout='', returncode=0)

    answers = iter([(True, 'ok'), (False, 'refused')])
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'run', run)
    monkeypatch.setattr(loops, '_load', lambda cfgdir=None: [{'id': 'abc123', 'interval': '15m'},
                                                             {'id': 'abc123', 'interval': '15m'}])
    monkeypatch.setattr(loops, 'schedule', lambda *a, **k: next(answers))
    migrate._sweep_loops(str(tmp_path), [], [])

    assert migrate.OLD_TASK_PREFIX not in crontab['text'], \
        'the old line survived next to its rescheduled twin and the loop would fire twice'
