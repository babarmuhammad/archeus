"""Round-2 probes for claude_sessions/llmcall.py (model output unwrapping, argv
built from caller values), plan_execute.py (plan timeout, plan file write),
review.py (findings settings, failed review, review_cli flags) and lessons.py
(model answer shapes, scan bookkeeping, auto-approve setting).

Seams: memory._claude_json / _claude_stdin, the review diff, load_memory and
save_memory are faked per test; subprocess.Popen raises under an autouse guard;
config.load_settings is empty and conventions.sync_to_global is a no-op so no
probe touches the real user CLAUDE.md or settings.

Strict xfails name the defect and file:line in the reason. Passing pins cover
behaviour the earlier probes did not reach.
"""

import builtins
import json
import math
import os
import subprocess

import pytest

from claude_sessions import (config, conventions, harnesses, lessons, llmcall,
                             memory, plan_execute, review)

_REAL_SYNC = conventions.sync_to_global


@pytest.fixture(autouse=True)
def guard(monkeypatch):
    def no_spawn(*a, **k):
        raise AssertionError('a probe tried to start a process')

    monkeypatch.setattr(subprocess, 'Popen', no_spawn)
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(conventions, 'sync_to_global', lambda *a, **k: False)


def _item(title='Keep', **over):
    item = {'title': title, 'summary': 'usage fetch needs retry-after',
            'kind': 'decision', 'confidence': 0.7, 'files': []}
    item.update(over)
    return item


def _extract(monkeypatch, payload):
    monkeypatch.setattr(lessons, '_transcript_tail', lambda proj, sid: 'USER: hi')
    monkeypatch.setattr(memory, '_claude_json', lambda *a, **k: payload)
    return lessons.extract_lessons('/proj', '/folder', 'abcdef1234')


# ── llmcall: argv and model output ───────────────────────────────────────────

def test_newline_in_an_extra_arg_stays_one_argv_element():
    argv, _stdin = llmcall.build_headless_args(
        'claude', 'p', extra_args=('--append-system-prompt', 'a\n--dangerously-skip-permissions'))
    assert 'a\n--dangerously-skip-permissions' in argv
    assert '--dangerously-skip-permissions' not in argv


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="llmcall.py:227 an error envelope with is_error and no "
                          "result is returned as the answer itself; review.py:191 "
                          "then reads findings=None as a clean review")
def test_error_envelope_is_not_an_answer():
    raw = json.dumps({'type': 'result', 'subtype': 'error_max_turns',
                      'is_error': True, 'total_cost_usd': 0.02})
    parsed, _cost = llmcall.unwrap_structured(raw)
    assert parsed is None


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="llmcall.py:222 total_cost_usd 1e400 (inf) is accepted as a "
                          "float; memory.py:907 charge() adds it to cost_usd_total, "
                          "which is then stored as inf")
def test_non_finite_cost_is_not_charged(monkeypatch):
    raw = '{"structured_output": {"lessons": []}, "total_cost_usd": 1e400}'
    monkeypatch.setattr(memory, 'headless_harness', lambda: harnesses.DEFAULT)
    monkeypatch.setattr(memory, '_claude_stdin', lambda *a, **k: raw)
    memory._claude_json('p', '/x', {})
    mem = {}
    memory.charge(mem)
    assert math.isfinite(mem.get('cost_usd_total', 0.0))


# ── plan_execute: timeout and plan file ──────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="plan_execute.py:36 a negative plan_timeout_sec passes "
                          "through int() unchanged, so every plan call times out at once")
def test_negative_plan_timeout_falls_back_to_default(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda: {'plan_timeout_sec': -5})
    assert plan_execute._plan_timeout() > 0


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), 'nan', 'abc'])
def test_unusable_plan_timeout_uses_the_default(monkeypatch, bad):
    """int() of NaN, inf and text raises, and _plan_timeout falls back."""
    monkeypatch.setattr(config, 'load_settings', lambda: {'plan_timeout_sec': bad})
    assert plan_execute._plan_timeout() == plan_execute._PLAN_TIMEOUT


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason="plan_execute.py:371-372 write_plan_file opens the user's plan "
                      "file with 'w' and writes in place; a write that fails after "
                      "the truncate leaves the previous plan empty")
def test_plan_file_write_that_fails_midway_keeps_the_previous_plan(monkeypatch, tmp_path):
    proj = tmp_path / 'proj'
    target = proj / plan_execute.PLAN_FILE
    target.parent.mkdir(parents=True)
    target.write_text('OLD PLAN', encoding='utf-8')
    target_abs = os.path.abspath(str(target))
    real_open = builtins.open

    class Broken:
        def __init__(self, f):
            self._f = f

        def write(self, s):
            raise OSError(28, 'disk full')

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self._f.close()
            return False

    def fake_open(file, mode='r', *a, **k):
        if 'w' in mode and os.path.abspath(str(file)) == target_abs:
            return Broken(real_open(file, mode, *a, **k))
        return real_open(file, mode, *a, **k)

    monkeypatch.setattr(builtins, 'open', fake_open)
    assert plan_execute.write_plan_file(str(proj), 'task', '1. new') == ''
    assert target.read_text(encoding='utf-8') == 'OLD PLAN'


# ── review: settings, failed call, flags ─────────────────────────────────────

def _review_env(monkeypatch, tmp_path, reply, settings=None):
    monkeypatch.setattr(config, 'load_settings', lambda: dict(settings or {}))
    monkeypatch.setattr(memory, 'load_memory', lambda *a, **k: {'entities': []})
    monkeypatch.setattr(memory, '_claude_json', lambda *a, **k: reply)
    monkeypatch.setattr(review, 'get_diff', lambda *a, **k: 'diff --git a/x b/x\n+x = 1\n')
    return str(tmp_path)


@pytest.mark.xfail(strict=True, raises=ValueError,
               reason="review.py:170 int(review_min_confidence) with a non-numeric "
                      "setting raises out of run_review; _plan_timeout and "
                      "budget_args fall back to the default for the same kind of value")
def test_non_numeric_min_confidence_setting_falls_back_to_default(monkeypatch, tmp_path):
    path = _review_env(monkeypatch, tmp_path, {'findings': []},
                       settings={'review_min_confidence': 'high'})
    assert review.run_review(path, None)['min'] == 80


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason="review.py:191-192 a review whose model call returned nothing "
                      "is an empty findings list, and review.py:210 renders it as "
                      "'No issues found'")
def test_a_review_that_got_no_answer_does_not_render_as_clean(monkeypatch, tmp_path):
    path = _review_env(monkeypatch, tmp_path, None)
    text = '\n'.join(review.render_lines(review.run_review(path, None)))
    assert 'No issues found' not in text


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason="review.py:250 a dangling '--branch' with no BASE leaves base=None "
                      "and reviews the working tree, reported as a normal review")
def test_dangling_branch_flag_is_refused(monkeypatch, tmp_path):
    (tmp_path / '.git').mkdir()
    monkeypatch.chdir(tmp_path)
    calls = []
    monkeypatch.setattr(review, 'run_review',
                        lambda *a, **k: calls.append(k) or
                        {'empty': True, 'findings': [], 'raw_count': 0, 'min': 80})
    rc = review.review_cli(['--branch'])
    assert rc != 0 and not calls


# ── lessons: model answer shapes, scan bookkeeping, settings ─────────────────

@pytest.mark.xfail(strict=True, raises=TypeError,
               reason="lessons.py:138 a non-list 'lessons' value (e.g. 5) raises "
                      "TypeError from the loop instead of yielding no lessons; "
                      "lessons.py:152 the same for a non-list 'files' value")
@pytest.mark.parametrize('payload', [{'lessons': 5}, {'lessons': [_item(files=5)]}])
def test_wrong_shape_model_answer_does_not_raise(monkeypatch, payload):
    assert isinstance(_extract(monkeypatch, payload), list)


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason="lessons.py:152 a string 'files' value is iterated per character, "
                      "so source_files gets 's', 'r', 'c', ...")
def test_files_given_as_a_string_is_not_split_into_characters(monkeypatch):
    out = _extract(monkeypatch, {'lessons': [_item(files='src/a.py')]})
    assert out and out[0]['files'] in ([], ['src/a.py'])


@pytest.mark.xfail(strict=True, raises=TypeError,
               reason="lessons.py:171,184 memory_lessons_autoapprove stored as text "
                      "('0.5') makes the confidence comparison raise TypeError and "
                      "aborts the merge")
def test_autoapprove_setting_given_as_text_does_not_raise(monkeypatch):
    monkeypatch.setattr(config, 'load_settings',
                        lambda: {'memory_lessons_autoapprove': '0.5'})
    mem = {'entities': [], 'session_counter': 0}
    lesson = {'title': 'T', 'summary': 's', 'kind': 'decision',
              'confidence': 0.9, 'files': [], 'name': 'T'}
    assert lessons.merge_lessons(mem, [lesson], 'sid') == 1


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason="lessons.py:254 a failed extraction (_claude_json returned None, "
                      "so extract_lessons gave []) is stored in lessons_scanned like a "
                      "completed scan, and the transcript is never retried")
def test_failed_extraction_leaves_the_session_for_a_retry(monkeypatch, tmp_path):
    mem = {'entities': [], 'session_counter': 0, 'lessons_scanned': {}}
    monkeypatch.setattr(memory, 'load_memory', lambda *a, **k: mem)
    monkeypatch.setattr(memory, 'save_memory', lambda *a, **k: True)
    monkeypatch.setattr(memory, 'charge', lambda m: 0.0)
    monkeypatch.setattr(memory, '_report_progress', lambda *a, **k: None)
    monkeypatch.setattr(lessons, '_transcript_tail', lambda proj, sid: 'USER: hi')
    monkeypatch.setattr(memory, '_claude_json', lambda *a, **k: None)
    lessons.scan_sessions(str(tmp_path), str(tmp_path), sids=['abcdef1234'])
    assert 'abcdef1234' not in mem['lessons_scanned']


# ── passing pins ─────────────────────────────────────────────────────────────

def test_sync_to_global_keeps_the_file_when_the_write_fails(monkeypatch, tmp_path):
    target = tmp_path / 'CLAUDE.md'
    target.write_text('Original text\n', encoding='utf-8')
    monkeypatch.setattr(conventions, 'sync_to_global', _REAL_SYNC)
    monkeypatch.setattr(config, 'global_claude_md_for', lambda cfgdir=None: str(target))
    monkeypatch.setattr(config, 'load_settings', lambda: {'conventions_to_global': True})
    monkeypatch.setattr(conventions, 'build_block', lambda: '## Rule\n- do x')
    monkeypatch.setattr(config, 'write_atomic', lambda *a, **k: False)
    assert _REAL_SYNC() is False
    assert target.read_text(encoding='utf-8') == 'Original text\n'

    assert target.read_text(encoding='utf-8') == 'Original text\n'
