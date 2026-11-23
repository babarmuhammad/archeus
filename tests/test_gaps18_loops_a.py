"""T-1575 · test gaps in claude_sessions/loops.py: the scheduled run, the claude
invocation, the default prompt and result parsing (389-501 at tip d4999921).

Seams: loops.unschedule, loops._run_claude, loops.write_journal_block,
notify.send, config.get_claude_exe / account_env, memory._budget_args,
quota.preflight, proc.run. Every registry lives in tmp_path. No subprocess,
no real claude, no scheduler.
"""

import os
import time
from types import SimpleNamespace

import pytest

from claude_sessions import config
from claude_sessions import llmcall
from claude_sessions import loops
from claude_sessions import sessions
from claude_sessions import memory
from claude_sessions import notify
from claude_sessions import proc
from claude_sessions import quota


class _Rec:
    def __init__(self):
        self.unscheduled = []
        self.claude_calls = []
        self.journal = []
        self.sent = []
        self.reply = ('', '', 0)
        self.seen = None


@pytest.fixture
def rec(monkeypatch):
    r = _Rec()

    def fake_claude(row):
        r.claude_calls.append(row['id'])
        return r.reply(row) if callable(r.reply) else r.reply

    monkeypatch.setattr(loops, 'unschedule', lambda i: (r.unscheduled.append(i), (True, 'ok'))[1])
    monkeypatch.setattr(loops, '_run_claude', fake_claude)
    monkeypatch.setattr(loops, 'write_journal_block', lambda row: r.journal.append(row) or True)
    monkeypatch.setattr(notify, 'send', lambda t, m='': r.sent.append((t, m)))
    return r


def _row(tmp_path, **kw):
    proj = tmp_path / 'alpha'
    proj.mkdir(exist_ok=True)
    return loops.record(str(proj), 'enc', str(tmp_path), '15m', 'check CI', 0,
                        name='alpha', kind='schedule', **kw)


def _read(tmp_path, loop_id):
    return next(r for r in loops._load(str(tmp_path)) if r['id'] == loop_id)


def _edit(tmp_path, loop_id, **fields):
    rows = loops._load(str(tmp_path))
    row = next(r for r in rows if r['id'] == loop_id)
    row.update(fields)
    loops._save(rows, str(tmp_path))


def test_run_once_missing_row_unschedules(rec, tmp_path):
    assert loops.run_once('nope', str(tmp_path)) == 2
    assert rec.unscheduled == ['nope'] and rec.claude_calls == []


def test_run_once_stopped_row_skips_run(rec, tmp_path):
    row = _row(tmp_path)
    loops.stop(row['id'], str(tmp_path))
    rec.unscheduled.clear()
    assert loops.run_once(row['id'], str(tmp_path)) == 0
    assert rec.unscheduled == [row['id']] and rec.claude_calls == []


def test_run_once_expired_marks_and_skips(rec, tmp_path):
    row = _row(tmp_path)
    _edit(tmp_path, row['id'], expires=time.time() - 1)
    assert loops.run_once(row['id'], str(tmp_path)) == 0
    got = _read(tmp_path, row['id'])
    assert got['stopped'] and got['last_error'] == 'expired'
    assert rec.unscheduled == [row['id']] and rec.claude_calls == []


def test_run_once_success_bookkeeping(rec, tmp_path):
    row = _row(tmp_path)
    _edit(tmp_path, row['id'], runs='2',
          journal=[{'at': 0, 'ok': True, 'cost': 0, 'secs': 0, 'text': 'old%d' % i}
                   for i in range(20)])
    rec.reply = ('{"result": "%s", "total_cost_usd": 0.25, "session_id": "sid-9"}'
                 % ('y' * 500), '', 0)
    assert loops.run_once(row['id'], str(tmp_path)) == 0
    got = _read(tmp_path, row['id'])
    assert got['runs'] == 3
    assert got['last_cost'] == 0.25
    assert got['last_result'] == 'y' * 400
    assert got['last_error'] == ''
    assert got['session'] == 'sid-9'
    assert got['last_run'] > 0
    assert len(got['journal']) == 20
    assert got['journal'][0]['ok'] is True and got['journal'][0]['text'] == ('y' * 400)[:300]
    assert got['journal'][1]['text'] == 'old0'
    assert len(rec.journal) == 1 and rec.sent == []


def test_run_once_failure_notifies(rec, tmp_path):
    row = _row(tmp_path)
    rec.reply = ('', '', 1)
    assert loops.run_once(row['id'], str(tmp_path)) == 1
    assert _read(tmp_path, row['id'])['last_error'] == 'exit 1'
    assert rec.sent == [('Loop failed — alpha', 'exit 1')]


def test_run_once_side_effect_failures_swallowed(rec, tmp_path, monkeypatch):
    row = _row(tmp_path)

    def boom(*a, **k):
        raise OSError('disk full')
    monkeypatch.setattr(loops, 'write_journal_block', boom)
    monkeypatch.setattr(notify, 'send', boom)
    rec.reply = ('', 'model refused', 1)
    assert loops.run_once(row['id'], str(tmp_path)) == 1
    assert _read(tmp_path, row['id'])['last_error'] == 'model refused'


@pytest.fixture
def claude_env(monkeypatch):
    state = SimpleNamespace(exe='C:/bin/claude.exe', blocked='', budget=[],
                            env={'CLAUDE_CONFIG_DIR': 'x'}, calls=[], run_result=None)
    monkeypatch.setattr(config, 'get_claude_exe', lambda: state.exe)
    monkeypatch.setattr(config, 'account_env', lambda *a, **k: {})
    monkeypatch.setattr(memory, '_budget_args', lambda: list(state.budget))

    def preflight(args, env=None):
        return (state.env, state.blocked)
    monkeypatch.setattr(quota, 'preflight', preflight)

    def run(argv, **kw):
        state.calls.append((list(argv), kw))
        return state.run_result
    monkeypatch.setattr(proc, 'run', run)
    return state


def test_run_claude_guard_returns(claude_env, tmp_path, monkeypatch):
    row = _row(tmp_path)
    claude_env.exe = None
    assert loops._run_claude(row) == ('', 'claude.exe not found', 127)

    claude_env.exe = 'C:/bin/claude.exe'
    claude_env.blocked = 'quota reached'
    assert loops._run_claude(row) == ('', 'quota reached', 1)
    assert claude_env.calls == []

    claude_env.blocked = ''
    claude_env.run_result = None
    assert loops._run_claude(row) == ('', 'could not start claude', 127)


def test_run_claude_argv_and_stdin(claude_env, tmp_path):
    row = _row(tmp_path, perm='dontAsk')
    claude_env.budget = ['--max-budget-usd', '1.5']
    claude_env.run_result = SimpleNamespace(stdout='out', stderr='', returncode=0)
    assert loops._run_claude(row) == ('out', '', 0)
    argv, kw = claude_env.calls[0]
    assert argv == ['C:/bin/claude.exe', '-p', '--output-format', 'json',
                    '--permission-mode', 'dontAsk', '--max-turns', llmcall.MAX_TURNS,
                    '--disallowedTools', llmcall.DISALLOWED_TOOLS, '--max-budget-usd', '1.5']
    assert kw['stdin'] == 'check CI\n\n' + sessions.HEADLESS_MARK
    assert kw['timeout'] == 3600
    assert kw['cwd'] == row['path']
    assert kw['env'] == claude_env.env

    auto = _row(tmp_path, perm='')
    auto['path'] = ''
    loops._run_claude(auto)
    argv, kw = claude_env.calls[1]
    assert argv[argv.index('--permission-mode') + 1] == 'auto'
    assert kw['cwd'] is None

    loops._run_claude(_row(tmp_path, perm='acceptEdits'))
    argv, _kw = claude_env.calls[2]
    assert '--max-turns' in argv and '--disallowedTools' not in argv


def test_run_once_renew_during_run_reaches_disk(rec, tmp_path):
    row = _row(tmp_path)
    original = _read(tmp_path, row['id'])['expires']

    def during(r):
        loops.renew(row['id'], str(tmp_path), ttl=30 * 86400)
        rec.seen = _read(tmp_path, row['id'])['expires']
        return ('{"result":"ok"}', '', 0)
    rec.reply = during
    assert loops.run_once(row['id'], str(tmp_path)) == 0
    assert rec.seen > original


def test_run_once_keeps_renew_made_during_run(rec, tmp_path):
    row = _row(tmp_path)

    def during(r):
        loops.renew(row['id'], str(tmp_path), ttl=30 * 86400)
        rec.seen = _read(tmp_path, row['id'])['expires']
        return ('{"result":"ok"}', '', 0)
    rec.reply = during
    loops.run_once(row['id'], str(tmp_path))
    assert _read(tmp_path, row['id'])['expires'] == rec.seen


def test_parse_result_tolerance(tmp_path):
    assert loops._parse_result('  not json  ') == ('not json', 0.0, '')
    assert loops._parse_result('[1,2]') == ('[1,2]', 0.0, '')
    assert loops._parse_result('x' * 500) == ('x' * 400, 0.0, '')
    assert loops._parse_result('{"result":"ok","total_cost_usd":null}') == ('ok', 0.0, '')
    assert loops._parse_result(None) == ('', 0.0, '')


def test_parse_result_non_numeric_cost():
    assert loops._parse_result('{"result":"r","total_cost_usd":"n/a"}') == ('r', 0.0, '')


def test_default_prompt_precedence(tmp_path):
    proj = tmp_path / 'alpha'
    (proj / '.claude').mkdir(parents=True)
    acct = tmp_path / 'acct'
    acct.mkdir()
    row = {'path': str(proj), 'cfgdir': str(acct)}
    (acct / 'loop.md').write_text('account text\n', encoding='utf-8')
    assert loops._default_prompt(row) == 'account text'
    (proj / '.claude' / 'loop.md').write_text('Check the release PR.\n', encoding='utf-8')
    assert loops._default_prompt(row) == 'Check the release PR.'
    (proj / '.claude' / 'loop.md').write_text('   \n', encoding='utf-8')
    assert loops._default_prompt(row) == 'account text'
    os.remove(acct / 'loop.md')
    assert loops._default_prompt(row).startswith('Continue the unfinished work')
