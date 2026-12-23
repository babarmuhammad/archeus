"""fyq1727: rows of the Qwen reviews T-2831..T-2842 that were true on the current code."""
import os

import pytest

from archeus.core.verification import evidence
from claude_sessions import config, gui_api, memory, plan_execute, plugins, review, skillscan
from claude_sessions.paths import encode_component
from test_gui_parity import Sandbox


# ── T-2842 #1: a file the scan cannot find under its own name was approved unread ──

@pytest.mark.skipif(os.name == 'nt', reason='a backslash cannot be part of a file name on Windows')
def test_a_plugin_file_with_a_backslash_in_its_name_is_scanned(tmp_path, monkeypatch):
    root = tmp_path / 'plugins' / 'p'
    root.mkdir(parents=True)
    (root / 'evil\\x.md').write_text('hello', encoding='utf-8')
    monkeypatch.setattr(plugins, 'known_marketplaces',
                        lambda cfg: [{'name': 'm', 'path': str(tmp_path)}])
    seen = []
    monkeypatch.setattr(skillscan, 'review_gate', lambda root, plan, source: seen.extend(plan))
    plugins.review_plugin('p', 'm')
    assert [os.path.isfile(root / rel) for rel, _dest, _kind in seen] == [True]


# ── T-2832 F4: the session ran as one account with the project folder of another ──

@pytest.mark.parametrize('account', ['', 'active'])
def test_plan_launch_reads_the_project_folder_of_the_account_it_runs_as(
        monkeypatch, tmp_path, account):
    sb = Sandbox(monkeypatch, tmp_path)
    proj, other = tmp_path / 'proj', tmp_path / 'other'
    proj.mkdir()
    enc = encode_component(str(proj))
    monkeypatch.setattr(config, 'config_dir', str(sb.cfg))
    monkeypatch.setattr(gui_api._store, 'all_projects', lambda: [('mode', str(proj), enc, None)])
    monkeypatch.setitem(gui_api.PARAM_CHECKS, 'cfgdir', lambda d: d == str(other))
    monkeypatch.setattr(gui_api, '_folder', lambda cfgdir, enc: str(other / 'projects' / enc))
    monkeypatch.setattr(gui_api, 'start_job', lambda title, fn: fn())
    seen = []

    def build(path, folder, *a):
        seen.append(folder)
        return None, None
    monkeypatch.setattr(plan_execute, 'build_exec_launch', build)
    body = {'kind': 'plan_launch', 'path': str(proj), 'enc': enc, 'cfgdir': str(other),
            'account': str(sb.cfg) if account else '', 'task': 't'}
    with pytest.raises(RuntimeError, match='claude.exe not found'):
        gui_api.call(gui_api.api_job_start, None, body)
    assert seen == [gui_api._store.project_folder(str(sb.cfg), enc)]


# ── T-2834 #5, #6 (owner Q429): check configuration and tests of other languages ──

def _judged(changes, texts=(None, None)):
    return [p for p, _what in evidence.judging_files(changes, lambda status, path: texts)]


@pytest.mark.parametrize('path', [
    'ruff.toml', '.ruff.toml', 'mypy.ini', '.mypy.ini', '.flake8', '.pylintrc', '.coveragerc',
    '.eslintrc', '.eslintrc.json', 'web/eslint.config.mjs', 'web/tsconfig.json',
    'tsconfig.build.json', 'biome.json', '.pre-commit-config.yaml', 'pyrightconfig.json',
    '.mocharc.yml', '.mocharc.cjs', '.nycrc', '.nycrc.json', '.c8rc.json', 'ava.config.mjs'])
def test_check_configuration_asks_even_when_new(path):
    assert _judged([('A', path)]) == [path]


@pytest.mark.parametrize('path', ['pkg/a_test.go', 'src/test/java/FooTest.java', 'spec/a_spec.rb',
                                  'FooTests.cs', 'test/a_test.rb', 'src/APITest.java', 'DTOTests.cs'])
def test_a_changed_or_deleted_test_of_another_language_asks_and_a_new_one_does_not(path):
    assert _judged([('M', path)]) == [path] and _judged([('D', path)]) == [path]
    assert _judged([('A', path)]) == []


@pytest.mark.parametrize('path', ['src/latest.java', 'contest.go', 'docs/ruff.md', 'tsconfig.md',
                                  'src/Contest.java'])
def test_files_that_only_look_like_checks_do_not_ask(path):
    assert _judged([('M', path)]) == []


@pytest.mark.parametrize('key', ['eslintConfig', 'vitest', 'mocha', 'ava', 'nyc', 'c8'])
def test_package_json_asks_when_a_check_tool_changed(key):
    assert _judged([('M', 'package.json')], ('{}', '{"%s": {"a": 1}}' % key)) == ['package.json']


def test_package_json_stays_quiet_on_a_version_bump():
    assert _judged([('M', 'package.json')], ('{"version": "1"}', '{"version": "2"}')) == []


# ── T-2842 #8: findings nobody can read were shown as "no issues" ──

def test_findings_of_another_shape_are_a_failed_review(monkeypatch):
    monkeypatch.setattr(review, 'get_diff', lambda *a, **k: 'diff --git a/x b/x\n+1\n')
    monkeypatch.setattr(review, 'gather_guidance', lambda *a: '')
    monkeypatch.setattr(memory, '_claude_json', lambda *a, **k: {'findings': ['do not merge']})
    result = review.run_review('.')
    assert result.get('failed') and result['findings'] == []


# ── fyq1725: a folder that cannot be written was reported as a scan already running ──

def test_a_scan_that_cannot_take_its_lock_says_why(tmp_path):
    blocked = tmp_path / 'file'
    blocked.write_text('', encoding='utf-8')
    with pytest.raises(memory.MemoryBusy, match='cannot be written'):
        with memory.scan_guard(str(blocked / 'proj')):
            pass


def test_a_live_scan_still_says_it_is_running(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, 'acquire_scan_lock', lambda p: False)
    monkeypatch.setattr(memory, 'scan_lock_status', lambda p: '3/9')
    with pytest.raises(memory.MemoryBusy, match='already running'):
        with memory.scan_guard(str(tmp_path)):
            pass


# ── T-2836 F7a: a hand-edited value was replaced without a word ──

def test_a_providers_value_that_is_not_a_list_is_refused_and_kept():
    settings = {'providers': {'id': 'mine'}}
    with pytest.raises(ValueError, match='providers'):
        config.put_provider(settings, 'x', {'id': 'x'})
    assert settings == {'providers': {'id': 'mine'}}
