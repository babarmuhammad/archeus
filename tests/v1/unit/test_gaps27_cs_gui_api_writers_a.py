"""T-1877: gap probes for the body-driven writer handlers of claude_sessions/gui_api.py
at worktree pv20-fxx8.

Source lines leaned on: gui_api.py:1101-1111 (api_tags_set), 1836-1851 (api_agent_create),
1854-1862 (api_agent_delete, the ok:false-on-OSError pattern), 2136-2149 (api_skill_create,
the non-string-name 400), 2160-2165 (api_global_claude_md_save), 2586-2600 (api_memory_auto_set),
2893-2903 (api_claude_md_save), 3037-3046 (api_loop_md_set), 3148-3153 (api_extra_paths_set),
3161-3166 (api_add_dirs_set); sessions.py:334-336, 371-383, 472-473; config.py:786-845
(write_atomic); jsonstore.py:29-58 (load marks an OSError path unreadable); claude_md.py:734-746.

Faked: every config root and the active account (tmp_path via monkeypatch), harness
homes, the user agents and personal skills dirs, the project resolver, the settings
file, the jsonstore unreadable registry, os.remove and os.replace for the failure
probes, and sessions.save_add_dirs for the refused-save probe. Nothing spawns a process,
opens a socket or reads the real home: gui_api.call() is used only where a body has no
cfgdir, because cfgdir is checked against the real harness homes.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from claude_sessions import agents, harnesses, jsonstore, skills  # noqa: E402
from claude_sessions import config as _c  # noqa: E402
from claude_sessions import gui_api, sessions  # noqa: E402

ENC = 'proj-a'


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    root = tmp_path / 'cfg'
    root.mkdir()
    monkeypatch.setattr(_c, 'config_dir', str(root))
    monkeypatch.setattr(_c, 'settings_file', str(root / 'archeus.json'))
    monkeypatch.setattr(_c, 'global_claude_md_for', lambda cfgdir=None: str(root / 'CLAUDE.md'))
    monkeypatch.setattr(skills, 'personal_dir', lambda cfgdir=None: str(root / 'skills'))
    monkeypatch.setattr(agents, 'user_agents_dir', lambda cfgdir=None: str(root / 'agents'))
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    return root


def _project_folder(cfg_root):
    d = cfg_root / 'projects' / ENC
    d.mkdir(parents=True, exist_ok=True)
    return d


def _read_settings(cfg_root):
    return json.loads((cfg_root / 'archeus.json').read_text(encoding='utf-8'))


# ── api_tags_set ─────────────────────────────────────────────

def test_tags_set_stores_nonempty_and_drops_empty(cfg):
    folder = _project_folder(cfg)
    assert gui_api.api_tags_set({}, {'cfgdir': str(cfg), 'enc': ENC, 'sid': 's1', 'tags': ['a']}) == {'ok': True}
    assert json.loads((folder / 'tags.json').read_text(encoding='utf-8')) == {'s1': ['a']}
    gui_api.api_tags_set({}, {'cfgdir': str(cfg), 'enc': ENC, 'sid': 's1', 'tags': []})
    assert json.loads((folder / 'tags.json').read_text(encoding='utf-8')) == {}


def test_tags_set_missing_sid_is_bad_request(cfg):
    _project_folder(cfg)
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_tags_set, {}, {'enc': ENC, 'tags': ['a']})


def test_tags_set_refuses_to_overwrite_a_non_dict_file(cfg):
    folder = _project_folder(cfg)
    (folder / 'tags.json').write_text('[1]', encoding='utf-8')
    gui_api.api_tags_set({}, {'cfgdir': str(cfg), 'enc': ENC, 'sid': 's1', 'tags': ['a']})
    assert (folder / 'tags.json').read_text(encoding='utf-8') == '[1]'


@pytest.mark.xfail(strict=True, reason="claude_sessions/gui_api.py:1108-1109 ignores save_tags' False "
                   "(sessions.py:371-376 refuses to overwrite a non-dict tags.json) and still returns ok:true")
def test_tags_set_reports_failure_when_save_refused(cfg):
    folder = _project_folder(cfg)
    (folder / 'tags.json').write_text('[1]', encoding='utf-8')
    out = gui_api.api_tags_set({}, {'cfgdir': str(cfg), 'enc': ENC, 'sid': 's1', 'tags': ['a']})
    assert out['ok'] is False


# ── api_memory_auto_set ──────────────────────────────────────

def test_memory_auto_set_writes_opt_in_and_clamps_interval(cfg):
    assert gui_api.api_memory_auto_set({}, {'enc': ENC, 'auto': True, 'interval': 10}) == {'ok': True}
    s = _read_settings(cfg)
    assert s['project_defaults'][ENC]['auto_memory'] is True
    assert s['auto_memory_interval'] == 60


def test_memory_auto_set_ignores_non_numeric_interval(cfg):
    (cfg / 'archeus.json').write_text(json.dumps({'auto_memory_interval': 300}), encoding='utf-8')
    gui_api.api_memory_auto_set({}, {'enc': ENC, 'auto': True, 'interval': 'abc'})
    assert _read_settings(cfg)['auto_memory_interval'] == 300


@pytest.mark.xfail(strict=True, reason="claude_sessions/gui_api.py:2593 bool(body.get('auto')) makes the "
                   "JSON string 'false' switch auto-memory on")
def test_memory_auto_set_string_false_does_not_enable(cfg):
    gui_api.api_memory_auto_set({}, {'enc': ENC, 'auto': 'false'})
    assert _read_settings(cfg)['project_defaults'][ENC]['auto_memory'] is False


@pytest.mark.xfail(strict=True, reason="claude_sessions/gui_api.py:2599-2601 ignores save_settings' False "
                   "(config.py:848-852 refuses when the settings file is unreadable) and returns ok:true")
def test_memory_auto_set_reports_failure_over_unreadable_settings(cfg):
    (cfg / 'archeus.json').mkdir()
    out = gui_api.api_memory_auto_set({}, {'enc': ENC, 'auto': True})
    assert out['ok'] is False


# ── api_loop_md_set ──────────────────────────────────────────

def test_loop_md_set_writes_then_blank_removes_user_file(cfg):
    p = cfg / 'loop.md'
    out = gui_api.api_loop_md_set({}, {'scope': 'user', 'cfgdir': str(cfg), 'text': 'do x'})
    assert out == {'ok': True, 'file': str(p)}
    assert p.read_text(encoding='utf-8') == 'do x'
    out = gui_api.api_loop_md_set({}, {'scope': 'user', 'cfgdir': str(cfg), 'text': '   '})
    assert out == {'ok': True, 'file': str(p), 'removed': True}
    assert not p.exists()


def test_loop_md_set_project_scope_with_unresolvable_path_is_bad_request(cfg, monkeypatch):
    from claude_sessions import paths
    monkeypatch.setattr(paths, 'resolve_dir', lambda raw: None)
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_loop_md_set({}, {'scope': 'project', 'path': 'nowhere', 'text': 'x'})


@pytest.mark.xfail(strict=True, reason="claude_sessions/gui_api.py:3045-3046 discards write_atomic's False "
                   "(config.py:786, returns False on failure) and reports ok:true")
def test_loop_md_set_reports_failure_when_write_refused(cfg, monkeypatch):
    monkeypatch.setattr(_c, 'write_atomic', lambda *a, **k: False)
    out = gui_api.api_loop_md_set({}, {'scope': 'user', 'cfgdir': str(cfg), 'text': 'do x'})
    assert out['ok'] is False


@pytest.mark.xfail(strict=True, reason="claude_sessions/gui_api.py:3042 os.remove is unguarded, so an OSError "
                   "escapes as a 500; api_agent_delete (gui_api.py:1861-1862) returns ok:false for the same case")
def test_loop_md_set_blank_text_remove_failure_is_ok_false(cfg, monkeypatch):
    p = cfg / 'loop.md'
    p.write_text('old', encoding='utf-8')
    real_remove = os.remove

    def refuse(path, *a, **k):
        if os.path.abspath(path) == os.path.abspath(p):
            raise PermissionError(13, 'refused by probe')
        return real_remove(path, *a, **k)

    monkeypatch.setattr(gui_api.os, 'remove', refuse)
    out = gui_api.api_loop_md_set({}, {'scope': 'user', 'cfgdir': str(cfg), 'text': ''})
    assert out['ok'] is False


@pytest.mark.xfail(strict=True, reason="claude_sessions/gui_api.py:3041 text=None reaches .strip() and raises "
                   "AttributeError; the module returns BadRequest for a wrong-typed body field "
                   "(api_skill_create, gui_api.py:2138-2139)")
def test_loop_md_set_null_text_is_bad_request(cfg):
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_loop_md_set, {}, {'scope': 'user', 'text': None})


# ── api_extra_paths_set / api_add_dirs_set ───────────────────

def test_extra_paths_set_strips_and_drops_blank_entries(cfg):
    folder = _project_folder(cfg)
    out = gui_api.api_extra_paths_set({}, {'cfgdir': str(cfg), 'enc': ENC, 'paths': [' /a ', '', '/b']})
    assert out == {'ok': True}
    assert (folder / 'extra-paths.txt').read_text(encoding='utf-8') == '/a\n/b'


def test_extra_paths_set_missing_key_clears_list(cfg):
    folder = _project_folder(cfg)
    gui_api.api_extra_paths_set({}, {'cfgdir': str(cfg), 'enc': ENC})
    assert (folder / 'extra-paths.txt').read_text(encoding='utf-8') == ''


@pytest.mark.xfail(strict=True, reason="claude_sessions/gui_api.py:3152 iterates a string 'paths' character by "
                   "character and writes one line per character; a wrong type is not rejected")
def test_extra_paths_set_string_is_bad_request(cfg):
    _project_folder(cfg)
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_extra_paths_set, {}, {'enc': ENC, 'paths': '/a/b'})


def test_add_dirs_set_writes_stripped_entries(cfg):
    folder = _project_folder(cfg)
    out = gui_api.api_add_dirs_set({}, {'cfgdir': str(cfg), 'enc': ENC, 'dirs': [' /x ', '', '/y']})
    assert out == {'ok': True}
    assert (folder / 'add-dirs.txt').read_text(encoding='utf-8') == '/x\n/y'


@pytest.mark.xfail(strict=True, reason="claude_sessions/gui_api.py:3165-3166 discards save_add_dirs' False "
                   "(sessions.py:472-473 returns write_atomic's result) and reports ok:true")
def test_add_dirs_set_reports_failure_when_write_refused(cfg, monkeypatch):
    _project_folder(cfg)
    monkeypatch.setattr(sessions, 'save_add_dirs', lambda folder, dirs: False)
    out = gui_api.api_add_dirs_set({}, {'cfgdir': str(cfg), 'enc': ENC, 'dirs': ['/x']})
    assert out['ok'] is False


@pytest.mark.xfail(strict=True, reason="claude_sessions/gui_api.py:3165 iterates a string 'dirs' character by "
                   "character; a wrong type is not rejected")
def test_add_dirs_set_string_is_bad_request(cfg):
    _project_folder(cfg)
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_add_dirs_set, {}, {'enc': ENC, 'dirs': '/x/y'})


# ── api_agent_create / api_agent_delete ──────────────────────

def test_agent_create_user_scope_writes_slugged_file(cfg):
    out = gui_api.api_agent_create({}, {'name': 'Diff Reader', 'description': 'reads diffs',
                                        'scope': 'user', 'body': 'do it'})
    p = cfg / 'agents' / 'diff-reader.md'
    assert out == {'ok': True, 'file': str(p)}
    assert 'name: Diff Reader' in p.read_text(encoding='utf-8')


def test_agent_create_project_scope_writes_under_given_project(cfg, tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    out = gui_api.api_agent_create({}, {'name': 'x', 'scope': 'project', 'path': str(proj)})
    assert out['ok'] is True
    assert (proj / '.claude' / 'agents' / 'x.md').exists()


def test_agent_create_missing_name_is_bad_request(cfg):
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_agent_create, {}, {'scope': 'user'})


@pytest.mark.xfail(strict=True, reason="claude_sessions/gui_api.py:1840 _slug(None) raises AttributeError; "
                   "api_skill_create answers a non-string name with BadRequest (gui_api.py:2138-2139)")
def test_agent_create_null_name_is_bad_request(cfg):
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_agent_create, {}, {'name': None, 'scope': 'user'})


@pytest.mark.xfail(strict=True, reason="claude_sessions/gui_api.py:1838 project scope with an empty path "
                   "writes '.claude/agents' relative to the process cwd; api_skill_create refuses it "
                   "(gui_api.py:2101)")
def test_agent_create_project_scope_empty_path_does_not_write_to_cwd(cfg, tmp_path, monkeypatch):
    work = tmp_path / 'work'
    work.mkdir()
    monkeypatch.chdir(work)
    try:
        gui_api.api_agent_create({}, {'name': 'x', 'scope': 'project', 'path': ''})
    except gui_api.BadRequest:
        pass
    assert not (work / '.claude').exists()


@pytest.fixture
def managed_home(cfg, monkeypatch):
    monkeypatch.setattr(harnesses, '_homes', lambda: [('claude', str(cfg))])
    monkeypatch.setattr(harnesses, 'managed_dir_names', lambda: {'.claude'})
    return cfg


def test_agent_delete_removes_managed_agent_file(managed_home):
    f = managed_home / 'agents' / 'x.md'
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text('---\n---\n', encoding='utf-8')
    assert gui_api.api_agent_delete({}, {'file': str(f)}) == {'ok': True}
    assert not f.exists()


def test_agent_delete_refuses_outside_and_traversal(managed_home, tmp_path):
    outside = tmp_path / 'outside' / 'x.md'
    outside.parent.mkdir()
    outside.write_text('keep', encoding='utf-8')
    traversal = os.path.join(str(managed_home), 'agents', '..', '..', 'outside', 'x.md')
    for bad in (str(outside), traversal):
        with pytest.raises(gui_api.BadRequest):
            gui_api.api_agent_delete({}, {'file': bad})
    assert outside.read_text(encoding='utf-8') == 'keep'


def test_agent_delete_refuses_non_markdown_and_empty(managed_home):
    f = managed_home / 'agents' / 'x.txt'
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text('keep', encoding='utf-8')
    for bad in (str(f), ''):
        with pytest.raises(gui_api.BadRequest):
            gui_api.api_agent_delete({}, {'file': bad})
    assert f.exists()


def test_agent_delete_missing_file_key_is_bad_request(managed_home):
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_agent_delete, {}, {})


def test_agent_delete_os_error_is_ok_false(managed_home, monkeypatch):
    f = managed_home / 'agents' / 'y.md'
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text('---\n---\n', encoding='utf-8')
    real_remove = os.remove

    def refuse(path, *a, **k):
        if os.path.abspath(path) == os.path.abspath(f):
            raise PermissionError(13, 'refused by probe')
        return real_remove(path, *a, **k)

    monkeypatch.setattr(gui_api.os, 'remove', refuse)
    out = gui_api.api_agent_delete({}, {'file': str(f)})
    assert out['ok'] is False and 'refused by probe' in out['error']


# ── api_skill_create ─────────────────────────────────────────

def test_skill_create_writes_personal_skill(cfg):
    out = gui_api.api_skill_create({}, {'name': 'Demo', 'description': 'does x', 'tools': 'Read'})
    d = cfg / 'skills' / 'demo'
    assert out == {'ok': True, 'dir': str(d)}
    text = (d / 'SKILL.md').read_text(encoding='utf-8')
    assert 'name: demo' in text and 'allowed-tools: Read' in text


def test_skill_create_traversal_name_stays_inside_skills_dir(cfg):
    for name in ('..', '../../evil'):
        out = gui_api.api_skill_create({}, {'name': name, 'description': 'd'})
        assert os.path.dirname(out['dir']) == str(cfg / 'skills')


def test_skill_create_non_string_or_missing_name_is_bad_request(cfg):
    for body in ({'name': None}, {'name': ['a']}, {'description': 'd'}):
        with pytest.raises(gui_api.BadRequest):
            gui_api.call(gui_api.api_skill_create, {}, body)


def test_skill_create_project_scope_without_path_is_bad_request(cfg):
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_skill_create, {}, {'name': 'x', 'scope': 'project'})


def test_skill_create_blocked_directory_is_ok_false(cfg):
    (cfg / 'skills').mkdir()
    (cfg / 'skills' / 'demo').write_text('a file, not a dir', encoding='utf-8')
    out = gui_api.api_skill_create({}, {'name': 'Demo', 'description': 'd'})
    assert out['ok'] is False


# ── api_global_claude_md_save ────────────────────────────────

def test_global_claude_md_save_writes_text(cfg):
    out = gui_api.api_global_claude_md_save({}, {'text': 'hello\n'})
    assert out == {'ok': True, 'path': str(cfg / 'CLAUDE.md')}
    assert (cfg / 'CLAUDE.md').read_text(encoding='utf-8') == 'hello\n'


def test_global_claude_md_save_non_string_text_is_ok_false_and_leaves_no_temp(cfg):
    out = gui_api.api_global_claude_md_save({}, {'text': None})
    assert out['ok'] is False
    assert not [n for n in os.listdir(cfg) if n.endswith('.tmp')]


def test_global_claude_md_save_replace_failure_keeps_old_file(cfg, monkeypatch):
    target = cfg / 'CLAUDE.md'
    target.write_text('old', encoding='utf-8')

    def refuse(src, dst):
        raise IsADirectoryError(21, 'refused by probe')

    monkeypatch.setattr(_c.os, 'replace', refuse)
    out = gui_api.api_global_claude_md_save({}, {'text': 'new'})
    assert out['ok'] is False
    assert target.read_text(encoding='utf-8') == 'old'
    assert not [n for n in os.listdir(cfg) if n.endswith('.tmp')]


# ── api_claude_md_save ───────────────────────────────────────

def test_claude_md_save_without_file_is_ok_false_and_creates_nothing(cfg, tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    out = gui_api.api_claude_md_save({}, {'path': str(proj), 'enc': ENC, 'text': 'hi'})
    assert out['ok'] is False
    assert not (proj / 'CLAUDE.md').exists()


@pytest.mark.xfail(strict=True, reason="claude_sessions/claude_md.py:741-743 turns an OSError on an existing "
                   "CLAUDE.md into 'no CLAUDE.md yet', so api_claude_md_save (gui_api.py:2901) reports a file "
                   "that is there as missing")
def test_claude_md_save_unreadable_file_is_not_reported_missing(cfg, tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    (proj / 'CLAUDE.md').mkdir()
    out = gui_api.api_claude_md_save({}, {'path': str(proj), 'enc': ENC, 'text': 'hi'})
    assert 'no CLAUDE.md' not in (out.get('error') or '')
