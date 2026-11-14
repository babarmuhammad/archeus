"""T-1857: claude_sessions/plan_execute.py at branch pv20-fxw4 (tip of this worktree).

Probes for branches the existing tests do not pin (tests/test_plan_execute.py,
tests/test_gaps13_plan_execute_a.py, tests/test_gaps20_plan_execute_a.py,
tests/test_gaps24_plan_execute_a.py). Every file is under tmp_path; every
process start is faked; no network.

The card's premises that do not match the source are not probed:
- plan files have no `steps` key and no step status (load_plan reads plan_text
  only, plan_execute.py:73-80; edit_plan actions are edit/delete/insert/move,
  plan_execute.py:120-179), so the shape and status probes are replaced by the
  real shape and by edit_plan boundaries.

Two strict xfails, both source defects:
- test_save_plan_failure_is_not_reported      plan_execute.py:68-70, :231, :388-389
- test_edit_plan_keeps_unicode_line_separator  plan_execute.py:131, :179
"""

import builtins
import os

import pytest

from claude_sessions import config, gui_api, memory, plan_execute, store, ui
from claude_sessions import paths as cs_paths

PLAN = '1. first step\n2. second step'


@pytest.fixture
def argv_seams(monkeypatch, tmp_path):
    rec = {'args': [], 'stdin': [], 'cancellable': []}
    exe = os.path.join(str(tmp_path), 'bin', 'claude.exe')
    monkeypatch.setattr(config, 'get_claude_exe', lambda: exe)
    monkeypatch.setattr(memory, '_budget_args', lambda: [])
    monkeypatch.setattr(plan_execute, '_plan_timeout', lambda: 5)
    monkeypatch.setattr(plan_execute, 'plan_store_path', lambda: str(tmp_path / 'last_plan.json'))

    def run_progress(args, prompt, label, msg, timeout=None, cwd=None, env=None):
        rec['args'].append(list(args))
        rec['stdin'].append(prompt)
        return ('1. step', False)
    monkeypatch.setattr(ui, 'run_with_progress_stdin', run_progress)

    def run_cancellable(args, **kw):
        rec['cancellable'].append(list(args))
        return 'critique'
    monkeypatch.setattr(gui_api, '_run_cancellable', run_cancellable)
    rec['exe'] = exe
    return rec


def _unreadable_open(monkeypatch, target, only_write=False):
    real_open = builtins.open
    want = os.path.normcase(os.path.abspath(str(target)))

    def fake_open(file, mode='r', *a, **k):
        if isinstance(file, (str, os.PathLike)) and \
                os.path.normcase(os.path.abspath(os.fspath(file))) == want:
            if not only_write or any(c in mode for c in 'wax+'):
                raise PermissionError(13, 'fake denied', str(file))
        return real_open(file, mode, *a, **k)
    monkeypatch.setattr(builtins, 'open', fake_open)


def test_bom_and_crlf_plan_file_loads(tmp_path):
    """plan_execute.py:76 opens utf-8-sig, so a BOM is stripped; :77 json.load
    accepts CRLF whitespace. A Windows editor that saved the file keeps working."""
    p = tmp_path / 'last_plan.json'
    p.write_bytes(b'\xef\xbb\xbf{\r\n  "plan_text": "1. a\\r\\n2. b"\r\n}\r\n')
    assert plan_execute.load_plan(str(p)) == '1. a\r\n2. b'


def test_truncated_json_returns_empty(tmp_path):
    """plan_execute.py:77 json.load raises ValueError on a cut-off file; :78 catches
    it and :79 returns ''."""
    p = tmp_path / 'last_plan.json'
    p.write_text('{"plan_text": "1. a\\n2. b', encoding='utf-8')
    assert plan_execute.load_plan(str(p)) == ''


@pytest.mark.parametrize('body', ['5', '"just a string"', 'null', 'true'])
def test_top_level_non_object_returns_empty(tmp_path, body):
    """plan_execute.py:77 calls .get on whatever json.load returned; a scalar
    raises AttributeError, which :78 catches and :79 turns into ''."""
    p = tmp_path / 'last_plan.json'
    p.write_text(body, encoding='utf-8')
    assert plan_execute.load_plan(str(p)) == ''


def test_non_utf8_bytes_return_empty(tmp_path):
    """plan_execute.py:76-78: a latin-1 byte fails the utf-8 read with
    UnicodeDecodeError, a ValueError subclass, so the caller gets '' not a crash."""
    p = tmp_path / 'last_plan.json'
    p.write_bytes(b'{"plan_text": "caf\xe9"}')
    assert plan_execute.load_plan(str(p)) == ''


@pytest.mark.parametrize('value', [7, ['1. a'], {'steps': []}, False])
def test_non_string_plan_text_returns_empty(tmp_path, value):
    """plan_execute.py:80 accepts only a str; anything else becomes ''."""
    import json
    p = tmp_path / 'last_plan.json'
    p.write_text(json.dumps({'plan_text': value}), encoding='utf-8')
    assert plan_execute.load_plan(str(p)) == ''


def test_unreadable_plan_file_returns_empty_without_raising(monkeypatch, tmp_path):
    """plan_execute.py:75-79: a PermissionError is an OSError, caught and turned
    into ''. The same '' comes back for a missing file, so a caller cannot tell
    unreadable from absent (the source has no other signal)."""
    p = tmp_path / 'last_plan.json'
    p.write_text('{"plan_text": "1. a"}', encoding='utf-8')
    _unreadable_open(monkeypatch, p)
    assert plan_execute.load_plan(str(p)) == ''
    assert plan_execute.load_plan(str(tmp_path / 'missing.json')) == ''


def test_edit_last_step_renumbers_and_keeps_notes():
    """plan_execute.py:144-145 rewrites only the matched line; :175-178 renumbers
    every step line; a note line between steps is not a step and is kept."""
    plan = '# T\n1. a\n2. b\nnote kept\n3. c'
    assert plan_execute.edit_plan(plan, 'edit', index=2, text='C') == \
        '# T\n1. a\n2. b\nnote kept\n3. C'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: plan_execute.py:131 and :179 split on U+2028 '
                          '(str.splitlines) and rejoin with newline, altering a note line')
def test_edit_plan_keeps_unicode_line_separator():
    """A non-step line that holds U+2028 must come back unchanged after an edit
    to another step. plan_execute.py:131 splits with str.splitlines, which breaks
    on U+2028, and :179 joins with '\\n', so the note is split into two lines.
    The test_edit_plan_roundtrip_preserves_non_step_lines premise says non-step
    lines are preserved."""
    plan = 'intro\u2028note\n1. a\n2. b'
    result = plan_execute.edit_plan(plan, 'edit', index=0, text='x')
    assert result == 'intro\u2028note\n1. x\n2. b'


def test_edit_plan_normalises_crlf_to_lf_on_every_line():
    """plan_execute.py:131 and :179: splitlines drops the CR and the join uses LF,
    so the whole plan comes back LF-only. Step text is intact; the line endings
    are not, which is the behaviour pinned here."""
    plan = '1. a\r\nnote\r\n2. b\r\n'
    result = plan_execute.edit_plan(plan, 'edit', index=1, text='y')
    assert result.splitlines() == ['1. a', 'note', '2. y']
    assert '\r' not in result


@pytest.mark.parametrize('target', ['abc', '', '1.5'])
def test_move_rejects_non_integer_target(target):
    """plan_execute.py:159-160: int(text) raises ValueError, which is what the
    TUI loop at :535 catches. It must not surface as TypeError."""
    plan = '1. a\n2. b\n3. c'
    with pytest.raises(ValueError):
        plan_execute.edit_plan(plan, 'move', index=0, text=target)


def test_option_shaped_plan_model_stays_in_its_argv_slot(argv_seams):
    """plan_execute.py:209-213 appends the model as the value after --model; a
    value that looks like a flag must stay one argv element and add no flag.
    Process start is faked by ui.run_with_progress_stdin (plan_execute.py:225-226)."""
    plan_execute._plan('task', '--dangerously-skip-permissions', '/proj', effort='')
    args = argv_seams['args'][0]
    assert args == [argv_seams['exe'], '-p', '--disallowedTools',
                    plan_execute._llmcall.DISALLOWED_TOOLS,
                    '--model', '--dangerously-skip-permissions']


def test_task_with_ansi_and_flag_text_stays_out_of_argv(argv_seams):
    """plan_execute.py:202-208: the task only reaches the prompt, which run() feeds
    over stdin (ui.run_with_progress_stdin, plan_execute.py:225-226). Control
    characters and flag-looking text must not change argv."""
    task = '--help\x1b[31m red\x1b[0m\n-p --dangerously-skip-permissions \x07'
    plan_execute._plan(task, 'claude-opus-5', '/proj', effort='high')
    args = argv_seams['args'][0]
    assert args == [argv_seams['exe'], '-p', '--disallowedTools',
                    plan_execute._llmcall.DISALLOWED_TOOLS,
                    '--model', 'claude-opus-5', '--effort', 'high']
    assert task in argv_seams['stdin'][0]


def test_headless_option_shaped_model_stays_in_its_argv_slot(argv_seams):
    """plan_execute.py:260-262: _headless puts the model after --model as one
    element. The process is faked by gui_api._run_cancellable (plan_execute.py:294)."""
    plan_execute._headless('--evil --flag', 'prompt', '/proj')
    args = argv_seams['cancellable'][0]
    assert args == [argv_seams['exe'], '-p', '--disallowedTools',
                    plan_execute._llmcall.DISALLOWED_TOOLS,
                    '--model', '--evil --flag']


def test_exec_argv_keeps_model_and_dir_values_in_their_slots(monkeypatch, tmp_path):
    """plan_execute.py:458-463: exec_model and each --add-dir value stay one argv
    element apiece, even when they look like flags. The task reaches the system
    prompt file, not argv, and is cut to 200 characters at :453."""
    from claude_sessions import sessions as _s
    exe = os.path.join(str(tmp_path), 'bin', 'claude.exe')
    proj = tmp_path / 'proj'
    proj.mkdir()
    folder = tmp_path / 'folder'
    folder.mkdir()
    flag_dir = tmp_path / '--add-me'
    flag_dir.mkdir()
    other = tmp_path / 'other'
    other.mkdir()
    monkeypatch.setattr(config, 'get_claude_exe', lambda: exe)
    monkeypatch.setattr(config, 'config_dir', str(tmp_path / 'cfg'))
    monkeypatch.setattr(_s, 'load_add_dirs', lambda f: [str(flag_dir), str(other)])
    monkeypatch.setattr(_s, 'read_extra_paths', lambda f: [])
    task = 'line one\nline two \x1b[0m ' + 'x' * 500
    args, env = plan_execute.build_exec_launch(str(proj), str(folder), task, '--evil-model')
    assert args == [exe, '--system-prompt-file',
                    os.path.join(str(proj), '.archeus', 'plan-system-prompt.txt'),
                    '--model', '--evil-model',
                    '--add-dir', str(flag_dir), str(other)]
    with open(args[2], encoding='utf-8') as f:
        pointer = f.read()
    assert task[:200] in pointer
    assert 'x' * 201 not in pointer


def test_write_plan_file_ignores_traversal_in_task(tmp_path):
    """plan_execute.py:364 builds the path from PLAN_FILE only; the task appears
    in the file body at :368. A task like '../../escape' must not move the file."""
    proj = tmp_path / 'proj'
    proj.mkdir()
    out = plan_execute.write_plan_file(str(proj), '../../escape', '1. a')
    assert out == os.path.join(str(proj), plan_execute.PLAN_FILE)
    assert not (tmp_path / 'escape').exists()
    assert open(out, encoding='utf-8').read().startswith('# Plan: ../../escape')


def test_encoded_project_folder_cannot_escape_cfgdir(tmp_path):
    """plan_execute.py:584-585 names the per-account folder with
    encode_component(project_path) and store.project_folder (store.py:71-79). The
    encoder maps every non-alphanumeric character to '-', so traversal text
    cannot leave <cfgdir>/projects."""
    cfgdir = str(tmp_path / 'acct')
    root = store.projects_root(cfgdir)
    for raw in ('..\\..\\..\\Windows', '../../../etc', 'C:\\x\\..\\..\\y'):
        enc = cs_paths.encode_component(raw)
        folder = store.project_folder(cfgdir, enc)
        assert os.path.commonpath([root, folder]) == root
        assert os.sep not in enc and '/' not in enc and '.' not in enc


def test_failed_plan_file_write_keeps_existing_plan(monkeypatch, tmp_path):
    """plan_execute.py:365-371: an open failure returns '' and the existing
    .archeus/plan-latest.md is not touched. The fake open raises for write modes
    only, before any byte is written."""
    proj = tmp_path / 'proj'
    target = proj / plan_execute.PLAN_FILE
    target.parent.mkdir(parents=True)
    target.write_text('OLD PLAN', encoding='utf-8')
    _unreadable_open(monkeypatch, target, only_write=True)
    assert plan_execute.write_plan_file(str(proj), 'task', '1. new') == ''
    assert target.read_text(encoding='utf-8') == 'OLD PLAN'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: plan_execute.py:70 drops write_atomic False result, '
                          'so save_plan reports nothing on failure (:231, :388-389 go on)')
def test_save_plan_failure_is_not_reported(monkeypatch, tmp_path):
    """plan_execute.py:68-70 ignores write_atomic's return value (config.py:786,
    returns False on failure). _plan at :231 and replan_from_plan at :388-389 then
    report the plan as saved. A failed save must be reported, by a raise or a
    False return."""
    target = tmp_path / 'last_plan.json'
    plan_execute.save_plan('1. old', str(target))

    def failing_replace(src, dst):
        raise OSError(28, 'No space left on device')
    monkeypatch.setattr(os, 'replace', failing_replace)
    try:
        result = plan_execute.save_plan('1. new', str(target))
    except OSError:
        return
    assert result is False
