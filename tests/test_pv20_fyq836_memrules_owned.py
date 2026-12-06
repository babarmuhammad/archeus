"""fyq836 #1 (memory5 #1), OWNER: with memory_rules on, sync_rules deletes and overwrites
archeus-mem-*.md files that lack the Archeus ownership marker. The marker check exists
only in the disabled branch. Six pinned tests (test_gaps6 failed_write, test_gaps12,
test_memauto, test_memrules, test_gaps27 x2) assert the enabled branch prunes and
rewrites unmarked archeus-mem-* files, so the fix needs an owner decision on those pins.
The strict xfails below pin the wanted behaviour until that decision lands.
"""
import os

import pytest

from claude_sessions import config, memrules


@pytest.fixture(autouse=True)
def enabled(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda: {'memory_rules': True})


def _ent(name):
    return {'name': name, 'type': 'component', 'repo': 'r', 'module': 'm',
            'summary': 's', 'source_files': ['m/a.py'], 'valid': True}


def _mem(entities):
    return {'entities': entities, 'relations': [], 'summaries': {}}


@pytest.mark.xfail(strict=True, reason='OWNER fyq836 #1: enabled branch prunes unmarked archeus-mem-* (pins)')
def test_enabled_empty_sync_keeps_a_user_file_named_like_a_rule(tmp_path):
    rules = tmp_path / '.claude' / 'rules'
    rules.mkdir(parents=True)
    user = rules / (memrules.RULE_PREFIX + 'notes.md')
    user.write_text('# my notes\n', encoding='utf-8')
    assert memrules.sync_rules(str(tmp_path), None, _mem([])) == []
    assert user.read_text(encoding='utf-8') == '# my notes\n'


@pytest.mark.xfail(strict=True, reason='OWNER fyq836 #1: enabled branch overwrites unmarked generated names (pins)')
def test_enabled_sync_does_not_overwrite_an_unmarked_file_at_a_generated_name(tmp_path):
    rules = tmp_path / '.claude' / 'rules'
    rules.mkdir(parents=True)
    name = memrules.rule_filename('r', 'm')
    user = rules / name
    user.write_text('mine', encoding='utf-8')
    memrules.sync_rules(str(tmp_path), None, _mem([_ent('A'), _ent('B')]))
    assert user.read_text(encoding='utf-8') == 'mine'


def test_enabled_sync_still_rewrites_and_prunes_its_own_rules(tmp_path):
    rules = tmp_path / '.claude' / 'rules'
    written = memrules.sync_rules(str(tmp_path), None, _mem([_ent('A'), _ent('B')]))
    assert written and (rules / written[0]).is_file()
    stale = memrules.sync_rules(str(tmp_path), None, _mem([]))
    assert stale == []
    assert not [n for n in os.listdir(rules) if n.startswith(memrules.RULE_PREFIX)]
