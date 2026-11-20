"""Round-52 hunt A: strict xfail probes for claude_sessions hooks and memhub.

Each probe states the correct behaviour and fails for the stated reason on the
current head. A probe that becomes a plain test is the fix's proof.
"""

import subprocess
import sys
import os

import pytest

from claude_sessions import limit_hook, memhub, memory, quota, rotate, render, ui, config, recall

ESC = chr(27)
FILTER = os.path.join(os.path.dirname(os.path.abspath(limit_hook.__file__)),
                      'testfilter_filter.py')


@pytest.mark.xfail(strict=True, reason='testfilter drops a failure-section source line that contains a pass word')
def test_failure_section_source_line_with_pass_word_is_kept():
    pass_word = "'" + 'o' + 'k' + "'"
    lines = ['collected 1 item', '', '=== FAILURES ===', '___ test_x ___',
             '    def test_x():', '>       assert run() == ' + pass_word,
             'E       AssertionError: assert None == ' + pass_word,
             'tests/test_x.py:3: AssertionError']
    lines += ['filler line %d' % i for i in range(12)]
    proc = subprocess.run([sys.executable, FILTER], input='\n'.join(lines).encode('utf-8'),
                          capture_output=True, check=False)
    out = proc.stdout.decode('utf-8')
    assert '>       assert run() == ' + pass_word in out


@pytest.mark.xfail(strict=True, reason='limit_hook latches the hook process default account, not the transcript account')
def test_limit_latch_goes_to_the_account_whose_transcript_it_is(tmp_path, monkeypatch):
    acct_b = tmp_path / 'acctB'
    transcript = acct_b / 'projects' / 'proj' / 'session.jsonl'
    monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False)
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    monkeypatch.setattr(quota, 'latch_file', lambda: str(tmp_path / 'latch.json'))
    # the hook latches the default home when no account is named; keep that in
    # a dict of this test's own, or it is seen by every later test in the process
    monkeypatch.setattr(quota, '_observed', {})
    monkeypatch.setattr(quota, '_window_observed', {})
    monkeypatch.setattr(rotate, 'offer', lambda *a, **k: (False, ''))
    limit_hook.handle({'cwd': str(tmp_path), 'session_id': 's1',
                       'transcript_path': str(transcript)})
    assert quota._key(str(acct_b)) in quota._window_observed


@pytest.mark.xfail(strict=True, reason='guard_hook treats an invalid regex as no match, so the rule never blocks')
def test_invalid_guard_regex_fails_closed(monkeypatch, capsys):
    import io
    import json
    from claude_sessions import guard_hook
    monkeypatch.setattr(sys, 'argv', ['guard_hook.py', 'command', '[', 'blocked'])
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps({'tool_input': {'command': 'danger'}})))
    assert guard_hook.main() == 2


def test_hub_frame_strips_escape_bytes_from_graph_timestamp(tmp_path, monkeypatch):
    frames = []
    hostile = ESC + ']52;c;QUFB' + chr(7) + '2026-11-19'
    mem = {'generated_at': hostile, 'entities': [{'type': 'module', 'name': 'a'}],
           'relations': [], 'module_edges': []}
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: mem)
    monkeypatch.setattr(memory, 'auto_enabled', lambda p, e: False)
    monkeypatch.setattr(recall, 'estimate_surfaces',
                        lambda p, f, s: {'digest_tokens': 0, 'rules': []})
    monkeypatch.setattr(render, 'render_frame', lambda lines: frames.append(list(lines)))
    monkeypatch.setattr(ui, 'wait_event', lambda: ('esc', None))
    memhub.hub_screen(str(tmp_path), str(tmp_path), 'proj')
    assert frames
    assert not any(ESC + ']' in line for line in frames[0])
