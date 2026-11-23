"""Round-52 owner decisions (fyq233): strict xfail probes, flipped by the fix commits.

Q199/Q298  the Now screen draws a non-int attention count
Q291       main.py's doctor line shows an 'unknown' Codex auth as its own state
Q293       transcript readers skip a physical line over the 8 MB cap
Q296       a non-string assistant text does not reach the CLAUDE.md scaffold
"""
import json

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import screens as SC
from claude_sessions import sessions, transcripts
from v1.unit.test_gaps_cli_tui_screens import make_app, render, said

OVER_CAP = 9 * 1024 * 1024


def _jsonl(tmp_path, *lines):
    path = tmp_path / 't.jsonl'
    path.write_text(''.join(lines), encoding='utf-8')
    return str(path)


@pytest.mark.xfail(strict=True, reason="now() formats the attention count with %d, so a "
                   "non-int count raises TypeError in the Now screen")
def test_now_with_a_non_int_attention_count_still_draws():
    app, _core = make_app({endpoints.list_missions(): {'missions': []},
                           endpoints.attention_items(): {'count': 'x', 'items': []}})
    assert 'Nothing needs you.' in said(render(app, SC.now))


@pytest.mark.xfail(strict=True, reason="iter_json reads a physical line of any length whole, "
                   "so a 9 MB line is yielded")
def test_iter_json_skips_a_line_over_the_cap(tmp_path):
    big = json.dumps({'type': 'huge', 'pad': 'x' * OVER_CAP}) + '\n'
    path = _jsonl(tmp_path, big, json.dumps({'type': 'small'}) + '\n')
    assert [o['type'] for o in transcripts.iter_json(path)] == ['small']


@pytest.mark.xfail(strict=True, reason="is_internal_session reads its first lines with no cap, "
                   "so a 9 MB sdk-cli line is read and counted")
def test_is_internal_session_skips_a_line_over_the_cap(tmp_path):
    big = json.dumps({'entrypoint': 'sdk-cli', 'pad': 'x' * OVER_CAP}) + '\n'
    path = _jsonl(tmp_path, big, json.dumps({'entrypoint': 'cli'}) + '\n')
    assert sessions.is_internal_session(path) is False


@pytest.mark.xfail(strict=True, reason="a Codex auth of 'unknown' gets no doctor row in main.py, "
                   "so the user cannot see it is unknown")
def test_harness_doctor_shows_unknown_auth_as_its_own_state(monkeypatch):
    from test_gaps16_main_b import detail_lines, doc_impl
    lines = detail_lines(monkeypatch, {'codex': '/bin/codex'},
                         impl=doc_impl({'version': '1.0', 'latest': '1.0', 'auth': 'unknown'}))
    assert lines[1].startswith('signed in') and lines[1].endswith('unknown')


@pytest.mark.xfail(strict=True, reason="a non-string assistant text enters the candidates, and "
                   "a later str method on it raises AttributeError")
def test_a_non_string_assistant_text_falls_back_to_the_scaffold(monkeypatch, tmp_path):
    from test_r52_t2224_c import _Proc, _Time
    import subprocess
    from claude_sessions import claude_md as cm, memory, quota

    line = json.dumps({'type': 'assistant',
                       'message': {'content': [{'type': 'text', 'text': ['x']}]}}) + '\n'
    monkeypatch.setattr(cm, 'time', _Time)
    monkeypatch.setattr(cm, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(cm, '_on_job_thread', lambda: True)
    monkeypatch.setattr(cm, 'text_input', lambda prompt, default='': default)
    monkeypatch.setattr(memory, 'extract_model', lambda: None)
    monkeypatch.setattr(quota, 'preflight', lambda argv, cfg: ({}, None))
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: _Proc([line]))
    fallbacks = []
    monkeypatch.setattr(cm, 'scaffold_claude_md',
                        lambda project_path, proj_folder=None: fallbacks.append(project_path))

    cm.ai_scaffold_claude_md(str(tmp_path))

    assert fallbacks == [str(tmp_path)]
