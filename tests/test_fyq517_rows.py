import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _app_js():
    with open(os.path.join(ROOT, 'claude_sessions', 'web', 'app.js'), encoding='utf-8') as f:
        return f.read()


def test_worktree_detail_names_an_unavailable_repo_instead_of_no_linked_worktrees():
    src = _app_js()
    at = src.index("One checkout, no linked worktrees.")
    assert 'r.unavailable' in src[at - 400:at]
    assert 'could not list' in src


def test_worktree_board_shows_a_partial_notice_when_the_board_is_partial():
    src = _app_js()
    start = src.index('async function drawWorktrees(){')
    body = src[start:src.index('\n}', start)]
    assert 'd.partial' in body


def _isolated_repos_cache(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    from claude_sessions import config as cfg, jsonstore, repos
    monkeypatch.setattr(cfg, 'config_dir', str(tmp_path / 'cfg'))
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    os.makedirs(cfg.config_dir, exist_ok=True)
    return repos


# Q-25: a corrupt repos cache is moved aside and rebuilt, not kept forever
def test_corrupt_repos_cache_is_quarantined_and_rebuilt(tmp_path, monkeypatch):
    import time
    repos = _isolated_repos_cache(tmp_path, monkeypatch)
    corrupt = '{"repos": {"a": '
    with open(repos._cache_file(), 'w', encoding='utf-8') as f:
        f.write(corrupt)
    assert repos._load_cache() == {}
    assert not os.path.exists(repos._cache_file())
    moved = [p for p in os.listdir(os.path.dirname(repos._cache_file()))
             if p.startswith('archeus-repostate.json.corrupt-')]
    assert len(moved) == 1
    with open(os.path.join(os.path.dirname(repos._cache_file()), moved[0]), encoding='utf-8') as f:
        assert f.read() == corrupt
    repos._save_cache({'repos': {'b': {'at': time.time(), 'dirty': 0}}})
    with open(repos._cache_file(), encoding='utf-8') as f:
        assert '"b"' in f.read()


# Q-28: a valid reset stamp is read through instant(), so it is never "unreadable"
def test_limit_passed_reads_a_valid_fractional_stamp_not_as_unreadable():
    from datetime import datetime, timezone
    from archeus.core.application import executions
    now = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc).timestamp()
    assert executions.limit_passed('2026-12-03T10:00:00.5Z', now) is False
    assert executions.limit_passed('2026-12-03T08:00:00.5Z', now) is True
    assert executions.limit_passed('not a time', now) is True


# Q-29: a long rule stem is cut to 60 characters plus a digest (Windows MAX_PATH)
def test_long_rule_filename_is_cut_to_sixty_characters_plus_a_digest():
    from claude_sessions import memrules
    name = memrules.rule_filename('r' * 120, 'module')
    stem = name[:-3]
    assert len(stem) <= 60 + 1 + 12
    assert stem.startswith(memrules.RULE_PREFIX + 'r')
    assert memrules.rule_filename('r' * 120, 'module') == name


# Q-30: the directories fresh_call_dir creates are made with mode 0700 (umask can only
# narrow that; no chmod, which the policy in test_p20_secrets reserves for discovery.py)
def test_fresh_call_dir_creates_its_new_directories_with_mode_0700(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    os.makedirs(str(tmp_path / 'archeus-home'))
    from archeus.infra import paths
    from archeus.core.domain import ids
    rid = ids.new_id('route_decision')
    made, real_mkdir = [], os.mkdir
    monkeypatch.setattr(paths.os, 'mkdir', lambda p, m=0o777, *a, **k: (
        made.append((os.path.basename(p), m)), real_mkdir(p, m, *a, **k))[1])
    leaf = paths.fresh_call_dir(rid)
    assert ('run', 0o700) in made
    assert ('calls', 0o700) in made
    assert os.path.isdir(leaf)


# Q-31 / Q-32: a Windows project root needs a drive; identical roots are one root
def test_create_project_refuses_a_driveless_root_on_windows(monkeypatch):
    if os.name != 'nt':
        pytest.skip('drive rule is Windows only')
    from archeus.core.application import world as W
    # from Python 3.13 on isabs itself refuses a path with no drive
    with pytest.raises(ValueError, match='drive|not absolute'):
        W.create_project(None, actor=None, name='app', root_paths=['/src'])


def test_create_project_dedupes_identical_roots_before_discovery(monkeypatch, tmp_path):
    from archeus.core.application import world as W
    seen = []

    class Stop(Exception):
        pass

    def discover(roots):
        seen.append(list(roots))
        raise Stop()

    monkeypatch.setattr(W.inspection, 'discover', discover)
    root = str(tmp_path / 'src')
    with pytest.raises(Stop):
        # as the route does: the project is built from the text, then its roots are searched
        W.inspection.search(W.new_project('app', [root, os.path.normcase(root)]).root_paths)
    assert len(seen[0]) == 1


# Q-34: a `**` Glob over more than 2000 entries fails closed (unclassified), not judged partially
def test_a_double_star_glob_over_two_thousand_entries_fails_closed(tmp_path):
    from archeus.core.execution import canonical
    for i in range(2001):
        (tmp_path / ('f%04d.txt' % i)).write_text('x', encoding='utf-8')
    acts, unclassified = canonical.canonicalise(
        'Glob', {'path': '.', 'pattern': '**/*.txt'}, {'workdir': str(tmp_path)})
    assert unclassified is True
    assert acts[0].action_class == 'exec'


# Q-35: an unclassified Glob is held on its pattern literal, not on the tool name
def test_an_unclassified_glob_is_held_on_its_pattern_not_the_tool_name(tmp_path):
    from archeus.core.execution import canonical
    acts, unclassified = canonical.canonicalise(
        'Glob', {'path': '.', 'pattern': '../*'}, {'workdir': str(tmp_path)})
    assert unclassified is True
    assert acts[0].target == 'Glob:../*'


# Q-36: an empty ENTER in the path prompt with exactly one drive fills that drive
@pytest.mark.skipif(os.name != 'nt', reason='drive letters')
def test_empty_enter_with_one_drive_fills_the_drive(monkeypatch):
    from types import SimpleNamespace
    from claude_sessions import ui
    seen_texts = []
    events = iter([('enter',), ('esc',)])

    def completions(text):
        seen_texts.append(text)
        return '', '', ['C:\\']

    stub = SimpleNamespace(render_frame=lambda f: None, header=lambda *a: '',
                           hint_keys=lambda k: '', content_width=lambda: 80,
                           clean=str, tail=lambda s, n: s, trunc=lambda s, n: s)
    monkeypatch.setattr(ui, 'render', stub)
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(ui, 'path_completions', completions)
    monkeypatch.setattr(ui, 'wait_event', lambda: next(events))
    assert ui.path_input('Open') is None
    assert seen_texts == ['', 'C:\\']


# Q-38: the mutation baseline run is capped at TIMEOUT_S and says so when it hits the cap
def test_mutation_baseline_is_capped_and_fails_with_a_clear_message(monkeypatch):
    import importlib.util
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location('mutate_p11_q38', os.path.join(root, 'tools', 'mutate_p11.py'))
    mp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mp)
    seen = {}

    def guard(tests, fail_fast=True, timeout=mp.TIMEOUT_S):
        seen['timeout'] = timeout
        return None, mp.TIMED_OUT

    monkeypatch.setattr(mp, 'pytest_guard', guard)
    with pytest.raises(SystemExit, match='did not finish'):
        mp._baseline(['tests/test_x.py'])
    assert seen['timeout'] == mp.TIMEOUT_S


# Q-39: the reset runs at most 5 s on a UI or HTTP thread, and a failed rotation says so
def test_automode_reset_timeout_is_five_seconds():
    from claude_sessions import automode
    assert automode._RESET_TIMEOUT == 5


def test_a_failed_denial_log_rotation_returns_false(tmp_path, monkeypatch):
    from claude_sessions import automode
    path = tmp_path / 'denied.jsonl'
    path.write_bytes(b'x' * (automode._MAX_BYTES + 10))

    def refuse(src, dst):
        raise OSError('replace refused')

    monkeypatch.setattr(automode.os, 'replace', refuse)
    assert automode._rotate(str(path)) is False
    assert automode._rotate(str(tmp_path / 'absent.jsonl')) is False
