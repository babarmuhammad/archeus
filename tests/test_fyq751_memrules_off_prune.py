"""fyq751: claude_sessions/memrules.py sync_rules. With memory_rules off the function
returns before the prune, so the archeus-mem-* rule files stay in .claude/rules/ and
Claude Code keeps loading them. Off must remove the files archeus wrote (prefix plus
the frontmatter marker render_rule always writes) and nothing else, and must not
create the folder.
"""
import os

import pytest

from claude_sessions import config, memrules


def _ent(name, module='pkg', files=('pkg/a.py',), **kw):
    e = {'name': name, 'type': 'component', 'repo': 'r', 'module': module,
         'summary': 's', 'source_files': list(files), 'valid': True}
    e.update(kw)
    return e


def _mem(entities):
    return {'entities': entities, 'relations': [], 'summaries': {}}


@pytest.fixture
def settings(monkeypatch):
    def set_(value):
        monkeypatch.setattr(config, 'load_settings', lambda: {'memory_rules': value})
    return set_


def test_turning_the_rules_off_removes_the_files_the_rules_wrote(tmp_path, settings):
    settings(True)
    written = memrules.sync_rules(str(tmp_path), None, _mem([_ent('A'), _ent('B')]))
    rules = os.path.join(str(tmp_path), '.claude', 'rules')
    assert written and os.path.isfile(os.path.join(rules, written[0]))
    settings(False)
    assert memrules.sync_rules(str(tmp_path), None, _mem([])) == []
    assert not [n for n in os.listdir(rules) if n.startswith(memrules.RULE_PREFIX)]


def test_turning_the_rules_off_keeps_files_that_are_not_archeus_rules(tmp_path, settings):
    rules = tmp_path / '.claude' / 'rules'
    rules.mkdir(parents=True)
    (rules / (memrules.RULE_PREFIX + 'handmade.md')).write_text('# mine\n', encoding='utf-8')
    (rules / 'my-own-rule.md').write_text('mine', encoding='utf-8')
    settings(False)
    assert memrules.sync_rules(str(tmp_path), None, _mem([])) == []
    assert (rules / (memrules.RULE_PREFIX + 'handmade.md')).read_text(encoding='utf-8') == '# mine\n'
    assert (rules / 'my-own-rule.md').read_text(encoding='utf-8') == 'mine'


def test_off_with_no_rules_folder_creates_nothing(tmp_path, settings):
    settings(False)
    assert memrules.sync_rules(str(tmp_path), None, _mem([])) == []
    assert not os.path.isdir(os.path.join(str(tmp_path), '.claude', 'rules'))


def test_turning_the_rules_off_keeps_a_user_file_named_like_a_rule(tmp_path, settings):
    settings(True)
    written = memrules.sync_rules(str(tmp_path), None, _mem([_ent('A'), _ent('B')]))
    rules = tmp_path / '.claude' / 'rules'
    (rules / 'archeus-mem-x.md').write_text('# mine, no marker\n', encoding='utf-8')
    (rules / 'user.md').write_text('mine', encoding='utf-8')
    settings(False)
    assert memrules.sync_rules(str(tmp_path), None, _mem([])) == []
    assert not (rules / written[0]).exists()
    assert (rules / 'archeus-mem-x.md').read_text(encoding='utf-8') == '# mine, no marker\n'
    assert (rules / 'user.md').read_text(encoding='utf-8') == 'mine'
