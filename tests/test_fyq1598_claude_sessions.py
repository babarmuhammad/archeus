"""fyq1598: confirmed defects in claude_sessions/ from triage-qwen-T-2778-2782.md.

F1  mcp.mask_detail decides masking on the hidden-character-stripped label, so a label spelled
    with a zero-width character inside an armed block is printed unmasked.
F5  gui_api._live_text and the memory_graph History read have no size cap and no fd-level
    regular-file check (check then act).
F7  config._temp_dir takes a relative USERPROFILE as the state base on POSIX.
F8  (OWNER, not changed here) config._our_private_dir refuses a link at the state base.
F8' denygen.not_written_reason names a JSON syntax fault as "not a plain JSON object", and the
    reason is computed after the settings lock is released.
F7' denygen flash text puts the path before the reason, so a narrow terminal cuts the reason.
F5' outputstyles.active_scope reads the project settings without the refusal that current and
    select apply.
F11 outputstyles._load reads the project settings after the health._refusal check (no fd check).
"""
import json
import os
import stat
import threading

import pytest

from claude_sessions import config, denygen, gui_api, health, mcp, outputstyles

BIG = 16 * 1024 * 1024


# ── F1 ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize('label', ['Status​', 'Status؜', 'Status‍'])
def test_secret_under_a_hidden_character_label_in_an_armed_block_is_masked(label):
    out = mcp.mask_detail(f'  Environment:\n    TOKEN=zzlab7\n  {label}: zzcred7\n')
    assert 'zzcred7' not in out
    assert 'zzlab7' not in out


def test_literal_field_label_in_an_armed_block_still_prints(monkeypatch):
    out = mcp.mask_detail('  Environment:\n    TOKEN=zzlab8\n  Status: zzcred8\n')
    assert '  Status: zzcred8' in out.splitlines()


# ── F5 / F9: memory graph and live text reads ────────────────────

def test_live_text_refuses_an_over_cap_file(tmp_path):
    p = tmp_path / 'CLAUDE.md'
    p.write_bytes(b'a' * (BIG + 1))
    assert gui_api._live_text(str(p)) is None


def test_live_text_still_reads_a_normal_file(tmp_path):
    p = tmp_path / 'CLAUDE.md'
    p.write_bytes(b'line one\r\nline two\n')
    assert gui_api._live_text(str(p)) == 'line one\r\nline two\n'


def test_live_text_refuses_a_link_out_of_the_project(tmp_path):
    outside = tmp_path / 'outside.md'
    outside.write_text('secret\n', encoding='utf-8')
    link = tmp_path / 'CLAUDE.md'
    try:
        os.symlink(str(outside), str(link))
    except (OSError, NotImplementedError):
        pytest.skip('no symlink privilege on this host')
    assert gui_api._live_text(str(link)) is None


def test_history_graph_over_cap_is_not_shaped(tmp_path, monkeypatch):
    monkeypatch.setattr(gui_api, '_known_project', lambda p: str(tmp_path))
    monkeypatch.setattr(gui_api, '_folder', lambda c, e: str(tmp_path))
    from claude_sessions import diffview
    monkeypatch.setattr(diffview, 'versions', lambda *a: [])
    graph = tmp_path / 'memory' / 'graph.json'
    graph.parent.mkdir()
    graph.write_text('{"entities": [' + ' ' * BIG + '], "relations": []}', encoding='utf-8')
    monkeypatch.setattr(diffview, 'target_path', lambda *a: str(graph))
    out = gui_api.api_history({'path': 'x', 'enc': 'x'}, {})
    mem = next(k for k in out['keys'] if k['key'] == 'memory_graph')
    assert mem['now'] is None


# ── F7: relative USERPROFILE on POSIX ───────────────────────────────

def test_relative_userprofile_does_not_put_the_state_folder_under_the_cwd(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.delenv('XDG_STATE_HOME', raising=False)
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setattr(config, '_USERPROFILE', 'relhome')
    cwd = tmp_path / 'cwd'
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    got = config._temp_dir(os_name='posix')
    assert os.path.isabs(got)
    assert not os.path.exists(cwd / 'relhome')
    assert os.path.realpath(got).startswith(os.path.realpath(str(home)) + os.sep)


# ── F8: link at the state base ──────────────────────────────────────

def test_private_dir_refused_when_the_folder_itself_is_a_link(tmp_path, monkeypatch):
    base = tmp_path / 'state'
    d = base / 'archeus'
    d.mkdir(parents=True)
    real_islink = os.path.islink
    monkeypatch.setattr(os.path, 'islink', lambda p: os.path.normcase(str(p)) == os.path.normcase(str(d)) or real_islink(p))
    monkeypatch.setattr(os, 'getuid', lambda: os.stat(d).st_uid, raising=False)
    assert config._our_private_dir(str(base), str(d)) is False


# ── F8' / F7': denygen reason text and ordering ─────────────────────

def _proj(tmp_path):
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    return proj


def test_invalid_json_settings_is_named_as_invalid_json(tmp_path):
    proj = _proj(tmp_path)
    (proj / '.claude' / 'settings.json').write_text('{"permissions": ', encoding='utf-8')
    assert 'not valid JSON' in denygen.not_written_reason(str(proj))


def test_refusal_reason_comes_before_the_path(tmp_path):
    proj = _proj(tmp_path)
    (proj / '.claude' / 'settings.json').write_bytes(b' ' * (health.MAX_SETTINGS_BYTES + 1))
    assert denygen.not_written_reason(str(proj)).startswith('larger than')


def test_reason_is_read_while_the_settings_lock_is_held(tmp_path, monkeypatch):
    monkeypatch.setattr(gui_api, '_known_project', lambda p: str(tmp_path))
    monkeypatch.setattr(denygen, 'scan_heavy', lambda p: [('Read(x)', 'why')])
    monkeypatch.setattr(denygen, 'merge_deny', lambda p, pats: None)
    seen = []

    def free_lock():
        got = config.SETTINGS_EDIT.acquire(blocking=False)
        if got:
            config.SETTINGS_EDIT.release()
        return got

    def probe(p):
        result = []
        t = threading.Thread(target=lambda: result.append(free_lock()))
        t.start()
        t.join()
        seen.append(result == [False])
        return 'reason'

    monkeypatch.setattr(denygen, 'not_written_reason', probe)
    gui_api.api_deny_apply({}, {'path': str(tmp_path)})
    assert seen == [True]


# ── F5' / F11: outputstyles project settings refusal and fd check ───

def _big_project_settings(tmp_path):
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    body = '{"outputStyle": "Terse"' + ' ' * health.MAX_SETTINGS_BYTES + '}'
    (proj / '.claude' / 'settings.json').write_text(body, encoding='utf-8')
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    return str(proj), str(cfg)


def test_active_scope_refuses_an_oversize_project_settings_like_current_does(tmp_path):
    proj, cfg = _big_project_settings(tmp_path)
    assert outputstyles.current(proj, cfg) == 'default'
    assert outputstyles.active_scope(proj, cfg) != 'project'


def test_current_refuses_an_oversize_project_settings_even_when_the_check_passes(tmp_path, monkeypatch):
    proj, cfg = _big_project_settings(tmp_path)
    monkeypatch.setattr(health, '_refusal', lambda project_path, p: '')
    assert outputstyles.current(proj, cfg) == 'default'
