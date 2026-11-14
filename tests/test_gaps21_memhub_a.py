"""Gap probes for claude_sessions/memhub.py (T-1679).

Probes: last_written counts only archeus-mem rule files and names nothing
without a project; _state splits lessons and falls back to the global hook flag;
set_memory_rules(False) never syncs; the worklog and auto-memory toggles flip the
stored flag and flash the new state. Seams: config load/save on an in-memory dict,
hooks.across_accounts recorded, memory/recall/diffview/workspace lookups faked,
every path under tmp_path.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config, diffview, hooks, memhub, memory, memrules, recall, workspace, worklog


@pytest.fixture
def world(monkeypatch, tmp_path):
    settings = {'project_defaults': {}, 'memory_rules': True, 'memory_prompt_hook': False}
    monkeypatch.setattr(config, 'load_settings', lambda: settings)
    monkeypatch.setattr(config, 'save_settings', lambda s: settings.update(s))
    monkeypatch.setattr(diffview, '_candidate_dirs', lambda p, f: [])
    monkeypatch.setattr(workspace, '_candidate_paths', lambda p, f: [])
    monkeypatch.setattr(memory, '_mem_dirs', lambda p, f: [])
    monkeypatch.setattr(recall, 'hits_log_path', lambda p, f: str(tmp_path / 'hits.log'))
    monkeypatch.setattr(memory, 'dirty_log_path', lambda p: str(tmp_path / 'dirty.log'))
    monkeypatch.setattr(worklog, 'worklog_path', lambda p: str(tmp_path / 'worklog.json'))
    return settings


def test_last_written_counts_only_archeus_rule_files(world, tmp_path):
    rules = tmp_path / 'proj' / '.claude' / 'rules'
    rules.mkdir(parents=True)
    mine = rules / 'archeus-mem-r-m.md'
    user = rules / 'team-style.md'
    mine.write_text('x', encoding='utf-8')
    user.write_text('y', encoding='utf-8')
    os.utime(mine, (1_000_000, 1_000_000))
    os.utime(user, (2_000_000, 2_000_000))

    out = memhub.last_written(str(tmp_path / 'proj'), None)

    assert out['rules'] == 1_000_000


def test_last_written_without_a_project_path_names_no_project_files(world, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    out = memhub.last_written('', None)

    assert 'worklog' not in out and 'dirty' not in out and 'rules' not in out


def test_state_splits_lessons_and_falls_back_to_the_global_hook_flag(world, monkeypatch, tmp_path):
    world['memory_prompt_hook'] = True
    mem = {'entities': [
        {'name': 'mod', 'type': 'module'},
        {'name': 'L1', 'type': 'lesson', 'status': 'pending'},
        {'name': 'L2', 'type': 'lesson', 'status': 'done'},
    ]}
    monkeypatch.setattr(memory, 'load_memory', lambda p, f: mem)
    monkeypatch.setattr(memory, 'auto_enabled', lambda p, enc: False)
    monkeypatch.setattr(recall, 'estimate_surfaces', lambda p, f, s: {'digest_tokens': 0, 'rules': []})

    st = memhub._state(str(tmp_path), None)

    assert st['hook_on'] is True and st['rules_on'] is True
    assert [e['name'] for e in st['entities']] == ['mod']
    assert [e['name'] for e in st['lessons']] == ['L1', 'L2']
    assert [e['name'] for e in st['pending']] == ['L1']


def test_turning_rules_off_saves_false_and_never_syncs(world, monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError('sync_rules must not run when rules are turned off')

    monkeypatch.setattr(memrules, 'sync_rules', refuse)

    assert memhub.set_memory_rules(False, str(tmp_path), 'folder', {'entities': []}) is False
    assert world['memory_rules'] is False


def test_worklog_toggle_turns_an_enabled_flag_off_without_installing(world, monkeypatch):
    world['project_defaults'] = {'enc1': {'worklog': True}}
    installs = []
    monkeypatch.setattr(hooks, 'across_accounts', lambda fn: installs.append(fn))
    flashes = []

    memhub._toggle_worklog('/p', {'enc': 'enc1'},
                           lambda msg, ok=False, secs=0: flashes.append((msg, ok)))

    assert world['project_defaults']['enc1']['worklog'] is False
    assert installs == []
    assert 'disabled' in flashes[0][0] and flashes[0][1] is False


def test_auto_toggle_enables_the_flag_under_the_project_and_says_so(world, tmp_path):
    flashes = []

    memhub._toggle_auto(str(tmp_path), {'enc': 'enc2', 'auto_on': False},
                        lambda msg, ok=False, secs=0: flashes.append((msg, ok)))

    assert world['project_defaults']['enc2']['auto_memory'] is True
    assert 'ENABLED' in flashes[0][0] and flashes[0][1] is True
