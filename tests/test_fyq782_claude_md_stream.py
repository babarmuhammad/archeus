"""fyq782 (T-9355 #1, #6): the AI-analyze stream parser survives a JSON null where it expects
an object or list, and the compress prompt names the marker the file actually holds."""
import io
import json

import pytest

from claude_sessions import claude_md, diffview, memory, quota, ui


class FakeProc:
    pid = 1
    returncode = 0

    def __init__(self, lines):
        self.stdin = io.StringIO()
        self.stdout = io.StringIO(''.join(line + '\n' for line in lines))
        self.stderr = io.StringIO('')

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0


@pytest.fixture
def quiet(monkeypatch):
    monkeypatch.setattr(claude_md, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(claude_md, '_on_job_thread', lambda: True)
    monkeypatch.setattr(claude_md.time, 'sleep', lambda s: None)
    monkeypatch.setattr(memory, 'extract_model', lambda: None)
    monkeypatch.setattr(quota, 'preflight', lambda argv, x: (argv, None))
    monkeypatch.setattr(ui, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(ui, 'text_input', lambda *a, **k: '')
    monkeypatch.setattr(claude_md, 'text_input', lambda *a, **k: '')
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: True)


def test_a_null_message_or_delta_does_not_discard_the_result(quiet, monkeypatch, tmp_path):
    body = '# Proj\n\n## Build\n\n' + '- keep this line: run the suite before every commit.\n' * 6
    lines = [json.dumps({'type': 'assistant', 'message': None}),
             json.dumps({'type': 'content_block_delta', 'delta': None, 'content': None}),
             json.dumps({'type': 'result', 'result': body})]
    monkeypatch.setattr(claude_md.subprocess, 'Popen', lambda argv, **kw: FakeProc(lines))
    monkeypatch.setattr(claude_md, 'scaffold_claude_md',
                        lambda *a, **k: pytest.fail('fell back to the scaffold'))
    claude_md.ai_scaffold_claude_md(str(tmp_path))
    assert 'keep this line' in (tmp_path / 'CLAUDE.md').read_text(encoding='utf-8')


def test_the_compress_prompt_names_the_marker_the_file_holds(quiet, monkeypatch, tmp_path):
    (tmp_path / 'CLAUDE.md').write_text(
        '# P\n\n<!-- ARCHEUS:KEEP:START -->\nkeep me\n<!-- ARCHEUS:KEEP:END -->\n', encoding='utf-8')
    sent = []
    monkeypatch.setattr(memory, '_claude_stdin',
                        lambda prompt, *a, **k: sent.append(prompt) or '')
    claude_md.ai_compress_claude_md(str(tmp_path))
    prompt = sent[0]
    assert 'Reproduce every @@ARCHEUS_KEEP_n@@' not in prompt
    assert 'Reproduce every @@ARCHEUS_KEEP_<n>@@' in prompt
