"""Round-28 gap probes for claude_sessions/claude_md.py (card T-1750).

Each probe names the source it reads. Strict xfails are source defects; the
rest pin branches no test covers.

1. ctxaudit.py:89-94 split_blocks pairs the first START with the next END. A stray
   MEMORY START above a real block hides the prose between them from the GUI
   editor, and set_manual_prose (claude_md.py:708-728) then deletes it. xfail.
2. ctxaudit.py:89-94 split_blocks ignores code fences (claude_md.py:44-48 does not).
   A MEMORY pair inside a fence is cut from "Your prose", so an unedited save
   deletes the fenced example. xfail.
3. claude_md.py:751-753 and :781 ai_compress_claude_md: the same plain find hides
   the fenced example from the model, and assemble never restores it. xfail.
4. claude_md.py:469-483 _build_autogen_block puts a README verbatim into the
   AUTOGEN block. A README line equal to AUTOGEN:END cuts the block (claude_md.py
   :521-532 _swap_block), so each refresh grows the file and repeats README text. xfail.
5. claude_md.py:186 and ctxaudit.py:94: on a CRLF file an unedited GUI save adds
   LF-only blank lines, so the file is not a fixed point after one save. xfail.
6. claude_md.py:1014-1017 ai_scaffold_claude_md update: `index(_AUTOGEN_START)` cuts
   the prompt inside a fenced example, so prose after it is never shown to the model
   and is dropped from the result (claude_md.py:1355-1358). xfail.
7. claude_md.py:54-60 _markers: a closing-looking line with an info string does not
   close a fence, so markers after it stay prose. Pass.
8. claude_md.py:40 and :60: a 4-backtick fence holds a 3-backtick line, and the
   markers inside it stay prose while a real block after it is found. Pass.
9. claude_md.py:656-681 and :708-728: a BOM survives an unedited GUI save. Pass.
10. claude_md.py:708-728 on an LF file: the second unedited save equals the third. Pass.
"""

import json
import os
import threading
import time
import types

import pytest

from claude_sessions import claude_md as cm
from claude_sessions import config as _cfg
from claude_sessions import ctxaudit, diffview, memory, quota, render, ui, workspace

S = _cfg._MEMORY_START
E = _cfg._MEMORY_END
AS = _cfg._AUTOGEN_START
AE = _cfg._AUTOGEN_END
PAD = 'Padding fact line that keeps the compression length floor satisfied.\n' * 3


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setattr(cm, 'read_extra_paths', lambda folder: [])
    monkeypatch.setattr(cm, 'find_git_repos', lambda root, max_depth=2: [])
    monkeypatch.setattr(cm, '_git', lambda args, repo: '')
    monkeypatch.setattr(cm, 'open_in_editor', lambda path: None)
    monkeypatch.setattr(_cfg, 'load_settings', lambda *a, **k: {})
    monkeypatch.setattr(diffview, 'record', lambda *a, **k: None)
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: True)
    monkeypatch.setattr(workspace, 'update_manifest', lambda *a, **k: None)
    monkeypatch.setattr(ui, 'flash', lambda *a, **k: None)


def _proj(tmp_path, text, name='p'):
    d = os.path.join(str(tmp_path), name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'CLAUDE.md'), 'wb') as f:
        f.write(text.encode('utf-8'))
    return d


def _raw(d):
    with open(os.path.join(d, 'CLAUDE.md'), 'rb') as f:
        return f.read()


def _text(d):
    return _raw(d).decode('utf-8')


def _gui_save(d):
    ok, err = cm.set_manual_prose(d, None, ctxaudit.split_blocks(_text(d))['manual'])
    assert ok, err
    return _raw(d)


@pytest.mark.xfail(strict=True, reason='OWNER: fyq1450 refuses a CLAUDE.md whose archeus markers are not exactly one START then one END (owner r52:345); this pin expects the old repair. Recommend: keep the refusal and retire or rewrite this pin.')
def test_gui_save_keeps_prose_between_a_stray_start_and_a_real_block(tmp_path):
    text = f"# P\n\nPROSE A\n{S}\nPROSE B\n\nPROSE C\n\n{S}\nDIGEST\n{E}\n"
    d = _proj(tmp_path, text)
    _gui_save(d)
    out = _text(d)
    assert 'PROSE B' in out and 'PROSE C' in out
    assert out.count('DIGEST') == 1


def test_gui_save_keeps_a_fenced_marker_example(tmp_path):
    text = f"# P\n\n```\n{S}\nexample\n{E}\n```\n\nUSER PROSE\n"
    d = _proj(tmp_path, text)
    _gui_save(d)
    out = _text(d)
    assert f"{S}\nexample\n{E}" in out
    assert 'USER PROSE' in out


def test_ai_compress_keeps_a_fenced_marker_example(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, '_claude_stdin',
                        lambda prompt, *a, **k: prompt.split('FILE:\n', 1)[1])
    text = f"# P\n\n{PAD}```\n{S}\nexample\n{E}\n```\n\nUSER PROSE\n\n{AS}\nold\n{AE}\n"
    d = _proj(tmp_path, text)
    assert cm.ai_compress_claude_md(d, None) is True
    out = _text(d)
    assert f"{S}\nexample\n{E}" in out
    assert 'USER PROSE' in out


def test_a_readme_marker_line_does_not_make_refresh_grow_the_file(tmp_path, monkeypatch):
    project = os.path.join(str(tmp_path), 'p')
    os.makedirs(project)
    with open(os.path.join(project, 'README.md'), 'w', encoding='utf-8') as f:
        f.write(f"intro\n{AE}\nmore text\n")
    monkeypatch.setattr(cm, 'find_git_repos', lambda root, max_depth=2: [project])

    def refresh(t):
        block = f"{AS}\n{cm._build_autogen_block(project, None)}{AE}\n"
        return cm.replace_machine_blocks(t, block, '')

    t = refresh('# P\n\n')
    t = refresh(t)
    settled = t
    t = refresh(t)
    assert t == settled
    assert t.count('more text') == 1


def test_crlf_gui_save_is_a_fixed_point_after_one_save(tmp_path):
    text = (f"# P\r\n\r\nUSER\r\n\r\n{S}\r\nmem\r\n{E}\r\n\r\n"
            f"{AS}\r\nold\r\n{AE}\r\n")
    d = _proj(tmp_path, text)
    _gui_save(d)
    second = _gui_save(d)
    assert _gui_save(d) == second


@pytest.mark.xfail(strict=True, reason=(
    "claude_md.py ai_scaffold update: the prompt cut is now fence-aware, but the rewritten "
    "file is the model's whole output (claude_md.py:1355-1358), so prose the model drops "
    "is still lost; a result-level guarantee needs a design decision"))
def test_ai_update_keeps_prose_after_a_fenced_autogen_example(tmp_path, monkeypatch):
    model_out = "# P\n\n## Project context\n" + PAD + "\n## Tech stack\nPython.\n"

    class _Stream:
        def __init__(self, lines):
            self._lines = list(lines)

        def readline(self):
            return self._lines.pop(0) if self._lines else ''

    class _Proc:
        def __init__(self, argv, **kwargs):
            self.stdin = types.SimpleNamespace(write=lambda s: None, close=lambda: None)
            self.stdout = _Stream([json.dumps({'type': 'result', 'result': model_out}) + '\n'])
            self.stderr = _Stream([])
            self.returncode = 0

        def wait(self):
            return 0

        def terminate(self):
            pass

    monkeypatch.setattr(cm, 'subprocess', types.SimpleNamespace(Popen=_Proc, PIPE=-1))
    monkeypatch.setattr(cm, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(quota, 'preflight', lambda argv, env: (None, None))
    monkeypatch.setattr(memory, 'extract_model', lambda: None)
    monkeypatch.setattr(cm, '_on_job_thread', lambda: True)
    monkeypatch.setattr(cm, 'text_input', lambda *a, **k: '')
    monkeypatch.setattr(render, 'render_frame', lambda frame: None)
    monkeypatch.setattr(cm, 'time', types.SimpleNamespace(time=time.time, sleep=lambda s: None))
    text = f"# P\n\n{PAD}```\n{AS}\nexample\n```\n\nUSER TAIL PROSE\n\n{AS}\nold\n{AE}\n"
    d = _proj(tmp_path, text)
    cm.ai_scaffold_claude_md(d, None)
    assert 'USER TAIL PROSE' in _text(d)


def test_a_fence_closer_with_an_info_string_does_not_close_the_fence():
    text = f"```\n{S}\nx\n{E}\n```python\n{S}\ny\n{E}\n```\n"
    assert cm.block_span(text, S, E) is None


def test_a_four_tick_fence_holds_a_three_tick_line_and_a_block_after_it_is_found():
    prefix = "````\n```\n" + f"{S}\nx\n{E}\n" + "```\n````\n"
    assert cm.block_span(prefix, S, E) is None
    text = prefix + f"{S}\nreal\n{E}\n"
    assert cm.block_span(text, S, E) == (len(prefix), len(text) - 1)


def test_a_bom_survives_an_unedited_gui_save(tmp_path):
    text = "﻿# P\n\nUSER\n\n" + f"{AS}\nold\n{AE}\n"
    d = _proj(tmp_path, text)
    _gui_save(d)
    out = _text(d)
    assert out.startswith('﻿# P')
    assert out.count('﻿') == 1


def test_an_lf_gui_save_is_a_fixed_point_after_one_save(tmp_path):
    text = f"# P\n\nUSER\n\n{S}\nmem\n{E}\n\n{AS}\nold\n{AE}\n"
    d = _proj(tmp_path, text)
    _gui_save(d)
    second = _gui_save(d)
    assert _gui_save(d) == second


def _ai_run(tmp_path, monkeypatch, proc_cls, frame=None):
    model_out = "# P\n\n## Project context\n" + PAD + "\n## Tech stack\nPython.\n"

    class _Stream:
        def __init__(self, lines):
            self._lines = list(lines)

        def readline(self):
            return self._lines.pop(0) if self._lines else ''

    class _Real(proc_cls):
        def __init__(self, argv, **kwargs):
            proc_cls.__init__(self, argv, **kwargs)
            self.stdout = _Stream([json.dumps({'type': 'result', 'result': model_out}) + '\n'])
            self.stderr = _Stream([])
            self.returncode = 0

    monkeypatch.setattr(cm, 'subprocess', types.SimpleNamespace(
        Popen=_Real, PIPE=-1, TimeoutExpired=Exception))
    monkeypatch.setattr(cm, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(quota, 'preflight', lambda argv, env: (None, None))
    monkeypatch.setattr(memory, 'extract_model', lambda: None)
    monkeypatch.setattr(cm, '_on_job_thread', lambda: True)
    monkeypatch.setattr(cm, 'text_input', lambda *a, **k: '')
    monkeypatch.setattr(render, 'render_frame', frame or (lambda f: None))
    monkeypatch.setattr(cm, 'time', types.SimpleNamespace(
        time=time.time, monotonic=time.monotonic, sleep=lambda s: None))
    d = _proj(tmp_path, f"# P\n\n{PAD}")
    cm.ai_scaffold_claude_md(d, None)


def test_stdin_is_closed_when_writing_the_prompt_raises(tmp_path, monkeypatch):
    """claude_md.py:1232-1238: a write that raises skipped the close, so the child
    waited for EOF until its 900 s ceiling."""
    closed = threading.Event()

    class _Stdin:
        def write(self, s):
            raise OSError('broken pipe')

        def close(self):
            closed.set()

    class _Proc:
        def __init__(self, argv, **kwargs):
            self.stdin = _Stdin()

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

        def terminate(self):
            pass

    _ai_run(tmp_path, monkeypatch, _Proc)
    assert closed.wait(5)


def test_a_claude_child_still_running_is_terminated_when_the_loop_raises(tmp_path, monkeypatch):
    """claude_md.py:1368-1372: the outer except scaffolded and returned without
    stopping the child, which could run to the 900 s ceiling."""
    terminated = []

    class _Proc:
        def __init__(self, argv, **kwargs):
            self.stdin = types.SimpleNamespace(write=lambda s: None, close=lambda: None)

        def poll(self):
            return None

        def wait(self, timeout=None):
            return 0

        def terminate(self):
            terminated.append(True)

    def boom(frame):
        raise RuntimeError('frame')

    from claude_sessions import proc as _proc
    monkeypatch.setattr(_proc, 'kill_group', lambda p, sig=15: p.terminate())
    _ai_run(tmp_path, monkeypatch, _Proc, frame=boom)
    assert terminated == [True]


def test_the_child_is_waited_on_with_a_timeout(tmp_path, monkeypatch):
    """claude_md.py:1366: a bare proc.wait() after the loop could hang forever."""
    waits = []

    class _Proc:
        def __init__(self, argv, **kwargs):
            self.stdin = types.SimpleNamespace(write=lambda s: None, close=lambda: None)

        def poll(self):
            return 0

        def wait(self, timeout=None):
            waits.append(timeout)
            return 0

        def terminate(self):
            pass

    _ai_run(tmp_path, monkeypatch, _Proc)
    assert waits and all(t is not None for t in waits)
