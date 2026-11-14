"""Gap probes for claude_sessions/statusline.py: wrong-shape stdin, NaN and
negative numbers, terminal control characters in echoed fields, width caps and
unicode width, and the installer on unreadable, corrupt or foreign settings.

Source lines leaned on: statusline.py:198-215 (_context_bit), 255-268
(_limit_bits), 344-364 (_mode_bit), 367-378 (_cost_bit), 381-400 (_cols, _fit),
403-424 (render_rows), 150-190 (_git_bits), 480-484 (is_installed), 550-578
(install, remove). render.py:41-49 (clean), 58-82 (disp_width, trunc).
jsonstore.py:28-55 (load, unreadable set). hooks.py:748-760 (_load, _save).

Faked: sl._load, config.all_config_dirs, rotate.enabled, events.record, and the
repos lookups in _git_bits. Everything else runs for real under tmp_path. No
process is spawned and no settings file outside tmp_path is read.
"""

import json
import re

import pytest

from claude_sessions import config as _c
from claude_sessions import events, repos, rotate
from claude_sessions import render as _r
from claude_sessions import statusline as sl

_SGR = re.compile(r'\x1b\[[0-9;]*m')
_PWN = '\x1b]0;pwned\x07'


def _plain(s):
    return _SGR.sub('', s)


@pytest.fixture(autouse=True)
def _isolated(monkeypatch):
    monkeypatch.setattr(sl, '_load', lambda p: {'entities': []})
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [])
    monkeypatch.setattr(rotate, 'enabled', lambda: False)
    monkeypatch.setattr(events, 'record', lambda *a, **k: None)
    monkeypatch.setattr(repos, 'owner_of', lambda p: None)
    monkeypatch.setattr(repos, 'summary', lambda *a, **k: {'repos': 0, 'dirty': 0})
    monkeypatch.delenv('COLUMNS', raising=False)


def _settings(cfg, text):
    cfg.mkdir(exist_ok=True)
    p = cfg / 'settings.json'
    p.write_text(text, encoding='utf-8')
    return p


# ── wrong shapes on stdin ─────────────────────────────────────

@pytest.mark.parametrize('payload', [
    pytest.param({'workspace': 'not-a-dict', 'context_window': {'used_percentage': 72}},
                 marks=pytest.mark.xfail(
                     strict=True, raises=AttributeError,
                     reason='defect: statusline.py:405-406 calls .get on workspace, so a '
                            'string workspace raises out of render_rows; the module promises '
                            'failure degrades to a shorter line (docstring, lines 17-20)')),
    pytest.param({'model': 'Opus 5', 'context_window': {'used_percentage': 72}},
                 marks=pytest.mark.xfail(
                     strict=True, raises=AttributeError,
                     reason='defect: statusline.py:407-408 calls .get on model, so a '
                            'string model raises out of render_rows; the module promises '
                            'failure degrades to a shorter line (docstring, lines 17-20)')),
], ids=['workspace-string', 'model-string'])
def test_a_non_dict_section_does_not_drop_the_rest_of_the_line(payload):
    """statusline.py:405-408 read workspace, cwd and model with bare .get calls,
    outside any try. The module docstring (lines 17-20) says every read is guarded.
    The context segment is independent of those reads and must still render.
    """
    out = _plain('\n'.join(sl.render_rows(payload)))
    assert 'ctx' in out, out


def test_string_numbers_are_not_drawn_as_numbers():
    """statusline.py:203-206 accept only real numbers for the percentage and the
    token fallback; 201-216 swallow anything else. A string '72' must draw nothing.
    """
    data = {'context_window': {'used_percentage': '72'},
            'rate_limits': {'five_hour': {'used_percentage': '41'}},
            'cost': {'total_cost_usd': '3.2'}}
    assert sl.render(data) == ''


def test_non_string_model_and_cwd_render_without_raising():
    """statusline.py:406-408 and 157 accept whatever type the payload carries:
    a numeric display_name is str()-ed by _fit (394), a numeric cwd is refused by
    _git_bits (157) and caught by the try in render_rows (414-416).
    """
    data = {'model': {'display_name': 5}, 'cwd': 12,
            'workspace': {'current_dir': None}}
    out = sl.render(data)
    assert '5' in _plain(out), out


# ── NaN, inf and negative numbers ─────────────────────────────

@pytest.mark.parametrize('bad', [
    pytest.param(float('nan'), marks=pytest.mark.xfail(
        strict=True, raises=AssertionError,
        reason='defect: statusline.py:370 tests cost <= 0 only, so NaN passes and '
               'prints "$nan" (json.loads accepts the NaN literal)')),
    pytest.param(float('inf'), marks=pytest.mark.xfail(
        strict=True, raises=AssertionError,
        reason='defect: statusline.py:370 accepts +inf and prints "$inf"')),
], ids=['nan', 'inf'])
def test_a_non_finite_cost_is_not_printed(bad):
    assert sl._cost_bit({'cost': {'total_cost_usd': bad}}) == ''


def test_a_negative_context_percentage_is_clamped_to_zero():
    """statusline.py:209 clamps the context percentage to [0, 100]."""
    out = _plain(sl._context_bit({'context_window': {'used_percentage': -40}}))
    assert '0% ctx' in out, out
    assert '-' not in out, out


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: statusline.py:209 min(100.0, nan) returns 100.0, so a NaN '
           'context percentage is drawn as a full red meter')
def test_a_nan_context_percentage_is_not_drawn_as_full():
    out = _plain(sl._context_bit({'context_window': {'used_percentage': float('nan')}}))
    assert '100%' not in out, out


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: statusline.py:205-206 accepts bool as a number in the token '
           'fallback; True/True gives 100% (line 203 refuses bools for the percentage)')
def test_boolean_token_counts_are_not_a_context_reading():
    out = _plain(sl._context_bit({'context_window': {
        'total_input_tokens': True, 'context_window_size': True}}))
    assert '100%' not in out, out


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: statusline.py:264 int(nan) raises inside the loop, and the '
           'try at 255/266 drops the whole list, so a NaN 5h window also loses 7d')
def test_a_nan_five_hour_window_does_not_hide_the_seven_day_one():
    out = [_plain(s) for s in sl._limit_bits({'rate_limits': {
        'five_hour': {'used_percentage': float('nan')},
        'seven_day': {'used_percentage': 50}}})]
    assert any('7d 50%' in s for s in out), out


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: statusline.py:262-264 prints a negative plan-window percentage '
           'as-is; _context_bit clamps the same kind of value at 209')
def test_a_negative_limit_percentage_is_not_printed():
    out = [_plain(s) for s in sl._limit_bits({'rate_limits': {
        'five_hour': {'used_percentage': -20}}})]
    assert not any('-' in s for s in out), out


# ── terminal control characters in echoed fields ──────────────

@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: statusline.py:394 neutralises only \\n and \\r; render.clean '
           '(render.py:41-49) strips escapes and controls and is unused here, though '
           'health.py:94 uses it for the same job')
@pytest.mark.parametrize('payload', [
    {'model': {'display_name': 'Opus' + _PWN}},
    {'output_style': {'name': 'learn' + _PWN}},
    {'agent': {'name': 'reviewer' + _PWN}},
    {'workspace': {'git_worktree': 'feat' + _PWN}},
], ids=['model', 'output-style', 'agent', 'worktree'])
def test_terminal_control_in_a_payload_field_never_reaches_the_row(payload):
    """A payload field is echoed into the row verbatim. An OSC sequence in it
    would rewrite the terminal title or worse, from the prompt on every turn."""
    assert '\x1b]0;pwned' not in sl.render(payload)


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: statusline.py:170 echoes the repo folder name unescaped')
def test_terminal_control_in_a_repo_folder_name_is_neutralised(monkeypatch, tmp_path):
    monkeypatch.setattr(repos, 'owner_of', lambda p: '/fake/proj' + _PWN)
    monkeypatch.setattr(repos, 'state', lambda root, refresh=False: {
        'branch': None, 'head': None, 'dirty': 0, 'ahead': 0, 'behind': 0})
    out = sl.render({'cwd': str(tmp_path)})
    assert '\x1b]0;pwned' not in out, repr(out)


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: statusline.py:172 prints the branch name unescaped; trunc keeps '
           'escape codes, so a control sequence in it passes through')
def test_terminal_control_in_a_branch_name_is_neutralised(monkeypatch, tmp_path):
    monkeypatch.setattr(repos, 'owner_of', lambda p: '/fake/proj')
    monkeypatch.setattr(repos, 'state', lambda root, refresh=False: {
        'branch': 'main' + _PWN, 'head': None, 'dirty': 0, 'ahead': 0, 'behind': 0})
    out = sl.render({'cwd': str(tmp_path)})
    assert '\x1b]0;pwned' not in out, repr(out)


# ── width caps and unicode width ──────────────────────────────

def test_a_huge_model_name_is_capped_to_the_columns(monkeypatch):
    """statusline.py:397-400: with COLUMNS set, every row is capped to COLUMNS-2
    display columns and the cut is marked."""
    monkeypatch.setenv('COLUMNS', '60')
    rows = sl.render_rows({'model': {'display_name': 'Opus-' + 'x' * 2000},
                           'context_window': {'used_percentage': 40}})
    assert rows
    for row in rows:
        assert _r.disp_width(row) <= 58, _r.disp_width(row)
    assert '…' in _plain(rows[0]), rows[0]


def test_wide_glyphs_are_counted_as_two_columns_when_capping(monkeypatch):
    """render.py:50-55 gives CJK and fullwidth glyphs width 2 and combining marks
    width 0; trunc (render.py:63-82) must respect that or a row overruns."""
    assert _r.disp_width('模') == 2
    assert _r.disp_width('é') == 1
    monkeypatch.setenv('COLUMNS', '30')
    row = sl.render_rows({'model': {'display_name': '模型' * 60}})[0]
    assert _r.disp_width(row) <= 28, _r.disp_width(row)
    assert _plain(row).endswith('…'), row


def test_a_truncated_coloured_row_keeps_every_escape_whole(monkeypatch):
    """render.py:63-82 never splits an escape code and appends C_RESET when it
    saw one, so a cut row cannot leave the prompt in a colour."""
    monkeypatch.setenv('COLUMNS', '40')
    row = sl.render_rows({'agent': {'name': 'a' * 200}})[0]
    assert row.endswith(_c.C_RESET), repr(row)
    assert re.fullmatch(r'(?:[^\x1b]|\x1b\[[0-9;]*m)*', row), repr(row)


# ── the installer on unreadable, corrupt or foreign settings ──

@pytest.mark.parametrize('foreign', [
    pytest.param('a-string', id='string'),
    pytest.param(['list'], id='list'),
])
@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason='defect: statusline.py:559 calls .get on statusLine, so a non-dict value '
           'raises out of install instead of refusing like a foreign command does')
def test_install_refuses_a_non_dict_statusline_without_raising(tmp_path, foreign):
    p = _settings(tmp_path / 'acct', json.dumps({'statusLine': foreign}))
    before = p.read_text(encoding='utf-8')
    ok, _ = sl.install(str(tmp_path / 'acct'))
    assert ok is False
    assert p.read_text(encoding='utf-8') == before


@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason='defect: statusline.py:483 (reached from remove at 574) calls .get on '
           'statusLine, so a non-dict value raises out of remove')
def test_remove_with_a_non_dict_statusline_does_not_raise(tmp_path):
    _settings(tmp_path / 'acct', json.dumps({'statusLine': 'a-string'}))
    ok, _ = sl.remove(str(tmp_path / 'acct'))
    assert ok is False


def test_a_directory_where_settings_json_should_be_is_never_written_over(tmp_path):
    """jsonstore.py:44-46 marks an OSError read as unreadable, and hooks._save
    (hooks.py:757-761) refuses to write a dict built from a failed read."""
    cfg = tmp_path / 'acct'
    (cfg / 'settings.json').mkdir(parents=True)
    ok, msg = sl.install(str(cfg))
    assert ok is False and msg == 'Write failed', msg
    assert (cfg / 'settings.json').is_dir()


@pytest.mark.parametrize('corrupt', ['{"hooks": {"Stop": [', '[]'], ids=['truncated', 'list'])
def test_a_corrupt_settings_file_is_moved_aside_before_install(tmp_path, corrupt):
    """jsonstore.py:28-55 treats a corrupt or wrong-shaped file as unusable and
    quarantines it (hooks.py:748-754), so install writes fresh but the user's
    bytes survive as a settings.json.corrupt-* sibling."""
    cfg = tmp_path / 'acct'
    _settings(cfg, corrupt)
    ok, _ = sl.install(str(cfg))
    assert ok is True
    saved = list(cfg.glob('settings.json.corrupt-*'))
    assert saved and saved[0].read_text(encoding='utf-8') == corrupt


def test_install_keeps_unrelated_settings_keys(tmp_path):
    cfg = tmp_path / 'acct'
    _settings(cfg, json.dumps({'outputStyle': 'learn', 'permissions': {'allow': ['Bash']},
                               'hooks': {'Stop': []}}))
    ok, _ = sl.install(str(cfg))
    assert ok is True
    s = json.loads((cfg / 'settings.json').read_text(encoding='utf-8'))
    assert s['outputStyle'] == 'learn'
    assert s['permissions'] == {'allow': ['Bash']}
    assert s['hooks'] == {'Stop': []}
    assert s['statusLine']['type'] == 'command'


def test_uninstall_leaves_a_foreign_statusline_untouched(tmp_path):
    """statusline.py:574-575: remove only acts when is_installed says the command
    names this package, so a user's own line and every other key survive."""
    cfg = tmp_path / 'acct'
    text = json.dumps({'statusLine': {'type': 'command', 'command': '~/mine.sh'},
                       'outputStyle': 'learn'})
    p = _settings(cfg, text)
    ok, msg = sl.remove(str(cfg))
    assert ok is False and msg == 'Not installed'
    assert p.read_text(encoding='utf-8') == text


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: statusline.py:560 treats any command containing the substring '
           '"claude_sessions" as ours, so a user script under such a path is overwritten')
def test_install_refuses_a_foreign_command_that_only_mentions_claude_sessions(tmp_path):
    cfg = tmp_path / 'acct'
    foreign = '/home/u/work/claude_sessions/my_line.sh'
    p = _settings(cfg, json.dumps({'statusLine': {'type': 'command', 'command': foreign}}))
    ok, _ = sl.install(str(cfg))
    assert ok is False
    assert foreign in p.read_text(encoding='utf-8')


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: statusline.py:483 is a substring match on "claude_sessions", so '
           'remove deletes a user command that only mentions the package path')
def test_uninstall_does_not_remove_a_foreign_command_that_mentions_claude_sessions(tmp_path):
    cfg = tmp_path / 'acct'
    foreign = '/home/u/work/claude_sessions/my_line.sh'
    p = _settings(cfg, json.dumps({'statusLine': {'type': 'command', 'command': foreign}}))
    ok, _ = sl.remove(str(cfg))
    assert ok is False
    assert foreign in p.read_text(encoding='utf-8')
