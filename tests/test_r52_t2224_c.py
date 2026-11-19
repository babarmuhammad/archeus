"""Review probe for T-2224 finding F7 (claude_md AI analyze): a non-string
`result` in the claude -p stream escapes ai_scaffold_claude_md.

The stream reader sits in the try block, but the validity check that reads the
result sits after it, so a dict or list result raises AttributeError out of the
function instead of falling back to the standard scaffold.
"""

import io
import json
import subprocess
import time

import pytest

from claude_sessions import claude_md as cm
from claude_sessions import memory
from claude_sessions import quota


class _Proc:
    pid = 0
    returncode = 0

    def __init__(self, lines):
        self.stdin = io.StringIO()
        self.stdout = io.StringIO(''.join(lines))
        self.stderr = io.StringIO('')

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return self.returncode

    def kill(self):
        pass

    def terminate(self):
        pass


class _Time:
    monotonic = staticmethod(time.monotonic)

    @staticmethod
    def sleep(seconds):
        time.sleep(min(seconds, 0.001))


@pytest.mark.xfail(strict=True, reason=(
    'T-2224 F7: a dict result reaches _valid_claude_md outside the try and '
    'raises AttributeError instead of falling back to the standard scaffold'))
@pytest.mark.parametrize('result', [{'text': 'x'}, ['x']])
def test_a_non_string_result_falls_back_to_the_scaffold(monkeypatch, tmp_path, result):
    line = json.dumps({'type': 'result', 'result': result}) + '\n'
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
