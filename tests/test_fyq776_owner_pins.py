"""OWNER pins for T-9357/T-9358 findings whose fix conflicts with a pinned test
or an open ruling. Each is a strict xfail: it turns into a failure (XPASS) the
day the ruling lands and the marker is removed."""
import inspect
import os
from unittest import mock

import pytest

from claude_sessions import config as cfg
from claude_sessions import hooks, loops, memrules, proc
from claude_sessions import main as main_mod
from claude_sessions import mcp as mcp_mod


@pytest.mark.xfail(strict=True, reason='OWNER: memrules.sync_rules returns before the prune '
                   'when memory_rules is off; tests/test_gaps6_claude_sessions_memrules.py '
                   '::test_disabled_has_no_work forbids listdir/remove on that path')
def test_turning_rules_off_removes_the_compiled_rule_files(monkeypatch, tmp_path):
    rules = tmp_path / '.claude' / 'rules'
    rules.mkdir(parents=True)
    stale = rules / (memrules.RULE_PREFIX + 'old.md')
    stale.write_text('x', encoding='utf-8')
    monkeypatch.setattr(cfg, 'load_settings', lambda: {'memory_rules': False})
    memrules.sync_rules(str(tmp_path), None, {})
    assert not os.path.exists(stale)


@pytest.mark.xfail(strict=True, reason='OWNER: loops.is_scheduled collapses a failed query into '
                   'False; tests/test_gaps9_loops_b.py::test_a_non_zero_crontab_listing_means_'
                   'not_scheduled_even_with_the_tag pins that collapse')
def test_a_failed_schedule_query_stays_unknown(monkeypatch):
    monkeypatch.setattr(proc, 'run', lambda *a, **k: None)
    assert loops.is_scheduled('fyq776probe') is None


@pytest.mark.xfail(strict=True, reason='OWNER: main.py imports projects_dir by value at import; '
                   'tests/harness.py and several test_fyq6xx/test_gaps27_main pins patch '
                   'main_mod.projects_dir, so reading config at use time needs a ruling')
def test_main_follows_a_moved_projects_dir(monkeypatch):
    monkeypatch.setattr(cfg, 'projects_dir', '/moved/projects')
    assert main_mod.projects_dir == '/moved/projects'


@pytest.mark.xfail(strict=True, reason='OWNER: global_claude_md_menu iterates the import-time '
                   'mcp_servers snapshot and has no refresh; mcp.py is an owner file')
def test_global_claude_md_menu_refreshes_the_server_list():
    assert 'refresh=True' in inspect.getsource(mcp_mod.global_claude_md_menu)


@pytest.mark.xfail(strict=True, reason='OWNER: memory-stale-on-change matcher omits MultiEdit; '
                   'tests/test_tui_hooks.py:369 pins the exact string and the matcher '
                   'semantics (regex search or whole name) are unknown')
def test_memory_matcher_names_multiedit():
    matcher = hooks.TEMPLATES['memory-stale-on-change']['entry']['matcher']
    assert 'MultiEdit' in matcher.split('|')
