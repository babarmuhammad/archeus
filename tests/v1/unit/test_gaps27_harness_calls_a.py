"""T-1793 (gaps27, slice a): branches of `archeus/harnesses/calls.py` that no existing
calls test pins. Already pinned elsewhere and not repeated: the spawn refusals and
failure naming (test_gaps_harnesses_calls G01-G05), usage and cost figures (G08-G11),
the deadline and the mark (G17-G18), the error envelope refused whole and the
truncated warning-prefixed answer (test_gaps3_harnesses_calls).

- P01 calls.py:196-199  a catalogue that raises falls back to the four family aliases, no efforts.
- P02 calls.py:200-205  a roster row's efforts reach its family alias and its dated id.
- P03 calls.py:113      Claude Code gets `--model` only when the spec names a model (llmcall.py:55-56).
- P04 calls.py:174-175  pi gets `--model` only when the spec names a model (pi.py:316).
- P05 calls.py:126-127  an error envelope with no `result` gets the fixed detail.
- P06 calls.py:127      an error envelope's `result` is cut to 500 characters.
- P07 calls.py:68-70    Claude Code discovery reports the binary when it is present.
- P08 calls.py:117-118  Claude Code exit 0 with whitespace-only output is a failure, not an answer.
- P09 calls.py:129      a schema answer with no structured_output is read from the envelope's
                        result text (llmcall.py:218-219).

Every OS and process seam is a stand-in: `llmcall.run_headless`, `llmcall.budget_args`,
`config.account_env`, `config.get_claude_exe`, `harnesses.exe` and `harnesses.disabled`.
No process starts, no home is read, no model is called.
"""

import json

import pytest

from archeus.harnesses import base, calls
from claude_sessions import config, harnesses, llmcall, models

_SPEC = dict(route_decision_id='rte_1', purpose='brain', prompt='P', workdir='.',
             schema=None, model=None, limits={}, no_tools=False)


def _spec(**kw):
    return base.CallSpec(**dict(dict(_SPEC, account=base.AccountRef('acc', 'acct-home')), **kw))


def _result(rc=0, stdout='', reason='', error='', timed_out=False):
    return llmcall.Result(rc, stdout, reason, error, timed_out)


class Runner:
    def __init__(self, result):
        self.result, self.seen = result, []

    def __call__(self, cmd, input_text=None, **kw):
        self.seen.append((cmd, input_text, kw))
        return self.result


@pytest.fixture
def spawn(monkeypatch, tmp_path):
    r = Runner(_result(stdout='{}'))
    monkeypatch.setattr(llmcall, 'run_headless', r)
    monkeypatch.setattr(llmcall, 'budget_args', lambda: [])
    monkeypatch.setattr(config, 'account_env', lambda home, harness=None: {'PATH': '/opt/bin'})
    monkeypatch.setattr(config, 'get_claude_exe', lambda: str(tmp_path / 'claude.exe'))
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: str(tmp_path / 'pi.exe'))
    monkeypatch.setattr(harnesses, 'disabled', lambda: set())
    return r


def test_p01_a_catalogue_that_raises_offers_only_the_four_aliases(monkeypatch):
    def boom():
        raise ValueError('catalogue is not JSON')

    monkeypatch.setattr(models, 'roster', boom)
    got = calls.claude_models()
    assert [(m.id, m.tier, m.efforts) for m in got] == [
        ('haiku', 'small', ()), ('sonnet', 'mid', ()), ('opus', 'large', ()),
        ('fable', 'large', ())]


def test_p02_a_roster_rows_efforts_reach_its_alias_and_its_dated_id(monkeypatch):
    monkeypatch.setattr(models, 'roster', lambda: [
        {'family': 'opus', 'id': 'claude-opus-4-6-20260101', 'efforts': ['low', 'high']},
        {'family': 'haiku', 'id': 'claude-haiku-4-5-20251001'},
    ])
    got = {m.id: m.efforts for m in calls.claude_models()}
    assert got == {
        'haiku': (), 'sonnet': (), 'opus': ('low', 'high'), 'fable': (),
        'claude-opus-4-6': ('low', 'high'), 'claude-haiku-4-5': (),
    }


def test_p03_claude_code_passes_model_only_when_the_spec_names_one(spawn):
    calls.ClaudeCodeCaller().call(_spec(model='opus'))
    calls.ClaudeCodeCaller().call(_spec())
    with_model, without = (cmd for cmd, _, _ in spawn.seen)
    assert with_model[with_model.index('--model') + 1] == 'opus'
    assert '--model' not in without


def test_p04_pi_passes_model_only_when_the_spec_names_one(spawn):
    calls.PiCaller().call(_spec(model='anthropic/claude-x'))
    (cmd, _, _), = spawn.seen
    assert cmd[-2:] == ['--model', 'anthropic/claude-x']
    calls.PiCaller().call(_spec())
    assert '--model' not in spawn.seen[1][0]


def test_p05_an_error_envelope_with_no_result_gets_the_fixed_detail(spawn):
    spawn.result = _result(rc=0, stdout=json.dumps({'is_error': True}))
    got = calls.ClaudeCodeCaller().call(_spec())
    assert (got.error, got.detail, got.text, got.parsed) == (
        'failed', 'the call reported an error', '', None)


def test_p06_an_error_envelope_result_is_cut_to_500_characters(spawn):
    spawn.result = _result(rc=0, stdout=json.dumps({'is_error': True, 'result': 'x' * 2000}))
    got = calls.ClaudeCodeCaller().call(_spec())
    assert got.error == 'failed'
    assert got.detail == 'x' * 500


def test_p07_claude_code_discovery_reports_the_binary_when_it_is_present(spawn, tmp_path):
    info = calls.ClaudeCodeCaller().discover()
    assert (info.id, info.installed, info.executable) == (
        'claude_code', True, str(tmp_path / 'claude.exe'))


def test_p08_claude_code_exit_zero_with_only_whitespace_is_a_failure(spawn):
    spawn.result = _result(rc=0, stdout='  \n ')
    got = calls.ClaudeCodeCaller().call(_spec())
    assert (got.error, got.detail, got.text, got.parsed) == (
        'failed', 'the call produced no output', '', None)
    assert len(spawn.seen) == 1


def test_p09_a_schema_answer_without_structured_output_is_read_from_its_result_text(spawn):
    spawn.result = _result(rc=0, stdout=json.dumps({'is_error': False, 'result': '{"ok": true}'}))
    got = calls.ClaudeCodeCaller().call(_spec(schema={'type': 'object'}))
    assert (got.error, got.parsed) == (None, {'ok': True})
