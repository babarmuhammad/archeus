"""Gap probes for claude_sessions/memrules.py (T-1681).

Probes: rendered header and lines drop the dash without a summary; no Relations line
when no relation has both ends in the unit; a relation without a verb reads as
"relates"; an unchanged rule file is not rewritten; a single-entity unit writes no
rule; an uncreatable rules folder writes nothing and raises nothing; rule filenames
are sanitised. Seams: config.load_settings and config.log stubbed, everything under
tmp_path.
"""

import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config, memrules


@pytest.fixture
def rules_on(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda: {'memory_rules': True})


def _ent(name, module='m', **kw):
    e = {'name': name, 'type': 'module', 'repo': 'r', 'module': module,
         'source_files': ['pkg/%s.py' % name]}
    e.update(kw)
    return e


def test_rule_lines_drop_the_dash_when_there_is_no_summary(rules_on):
    body = memrules.render_rule('r', 'm', '', [_ent('A'), _ent('B', summary='   ')], [])

    lines = body.splitlines()
    assert '# r/m' in lines
    assert '- A (module)' in lines and '- B (module)' in lines


def test_no_relations_line_when_no_relation_has_both_ends_in_the_unit(rules_on):
    rels = [{'source': 'A', 'target': 'Z', 'rel': 'uses'},
            {'source': 'Y', 'target': 'B', 'rel': 'uses'}]

    body = memrules.render_rule('r', 'm', 's', [_ent('A'), _ent('B')], rels)

    assert 'Relations:' not in body


def test_a_relation_without_a_verb_renders_as_relates(rules_on):
    body = memrules.render_rule('r', 'm', 's', [_ent('A'), _ent('B')], [{'source': 'A', 'target': 'B'}])

    assert 'Relations: A relates B' in body


def test_an_unchanged_rule_file_is_not_rewritten(monkeypatch, tmp_path, rules_on):
    mem = {'entities': [_ent('A'), _ent('B')], 'relations': [], 'summaries': {}}
    assert memrules.sync_rules(str(tmp_path), 'folder', mem) == ['archeus-mem-r-m.md']
    p = tmp_path / '.claude' / 'rules' / 'archeus-mem-r-m.md'
    os.utime(p, (1_000_000, 1_000_000))

    assert memrules.sync_rules(str(tmp_path), 'folder', mem) == ['archeus-mem-r-m.md']
    assert os.path.getmtime(p) == 1_000_000


def test_a_unit_with_one_entity_writes_no_rule_and_is_not_reported(tmp_path, rules_on):
    mem = {'entities': [_ent('A', module='m1'), _ent('B', module='m1'), _ent('C', module='m2')],
           'relations': [], 'summaries': {}}

    assert memrules.sync_rules(str(tmp_path), 'f', mem) == ['archeus-mem-r-m1.md']
    assert not (tmp_path / '.claude' / 'rules' / 'archeus-mem-r-m2.md').exists()


def test_an_uncreatable_rules_folder_writes_nothing_and_raises_nothing(monkeypatch, tmp_path, rules_on):
    def refuse(*a, **k):
        raise OSError('denied')

    logged = []
    monkeypatch.setattr(memrules.os, 'makedirs', refuse)
    monkeypatch.setattr(config, 'log', SimpleNamespace(exception=lambda *a, **k: logged.append(a)))
    mem = {'entities': [_ent('A'), _ent('B')], 'relations': [], 'summaries': {}}

    assert memrules.sync_rules(str(tmp_path), 'f', mem) == []
    assert not (tmp_path / '.claude').exists()
    assert logged


def test_rule_filenames_are_sanitised_and_blank_names_fall_back_to_root():
    assert memrules.rule_filename('repo', 'my module!') == 'archeus-mem-repo-my_module.md'
    assert memrules.rule_filename('', '') == 'archeus-mem-root-root.md'
