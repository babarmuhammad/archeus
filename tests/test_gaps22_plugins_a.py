"""T-1707: claude_sessions/plugins.py probes, round 25, self-carded.

Probes, with the branch each one reaches:
1. installed 173          a list-shaped 'plugins' value is not an inventory (strict xfail)
2. installed 176-177      a string entry does not hide the good rows (strict xfail)
3. installed 176          a single dict-shaped entry is one row
4. contents 199, 221      an empty installPath reads nothing from the working directory (strict xfail)
5. review_plugin 472-476  the marketplace root itself ('' and '.') is refused before any gate or prompt
6. review_plugin 473-476  an absolute path as the plugin name is refused
7. add_marketplace 398-401 a three-segment source is refused before the CLI runs

Already pinned elsewhere and not repeated: BOM and corrupt inventories
(test_gaps6_claude_sessions_plugins_b), packaging names including skills/license/
(same file), '../../' traversal (same file), ext:: and dash-named sources
(test_gaps6_claude_sessions_plugins_a), recommendations (test_gaps10_plugins_a).
"""

import json
import types

import pytest

from claude_sessions import diffview, plugins, skillscan


def _acct(tmp_path, body):
    d = tmp_path / 'acct' / 'plugins'
    d.mkdir(parents=True, exist_ok=True)
    (d / 'installed_plugins.json').write_text(json.dumps(body), encoding='utf-8')
    return str(tmp_path / 'acct')


@pytest.fixture
def review(monkeypatch, tmp_path):
    root = tmp_path / 'market'
    (root / 'plugins').mkdir(parents=True)
    rec = types.SimpleNamespace(gate=[], confirms=[])
    monkeypatch.setattr(plugins, 'known_marketplaces', lambda cfg_dir=None: [
        {'name': 'm', 'path': str(root), 'source': '', 'repo': '', 'updated': ''}])
    monkeypatch.setattr(skillscan, 'review_gate',
                        lambda *a, **k: rec.gate.append(a) or True)
    monkeypatch.setattr(diffview, 'confirm',
                        lambda *a: rec.confirms.append(a) or True)
    return rec


@pytest.mark.xfail(strict=True, reason="plugins.py:173 calls .items() on a list-shaped "
                   "'plugins' value and raises AttributeError; the module says it reads "
                   "both files defensively")
def test_list_shaped_plugins_value_is_an_empty_inventory(tmp_path):
    cfg = _acct(tmp_path, {'version': 2, 'plugins': [{'p@m': [{'scope': 'user'}]}]})
    assert plugins.installed(cfg) == []


@pytest.mark.xfail(strict=True, reason="plugins.py:176-177 calls e.get on a string entry "
                   "and raises AttributeError, so one bad entry hides every good row")
def test_a_string_entry_does_not_hide_the_good_rows(tmp_path):
    cfg = _acct(tmp_path, {'version': 2, 'plugins': {
        'p@m': ['oops', {'scope': 'user', 'installPath': '/a'}]}})
    assert [r['key'] for r in plugins.installed(cfg)] == ['p@m']


def test_a_single_dict_entry_is_one_row(tmp_path):
    cfg = _acct(tmp_path, {'version': 2, 'plugins': {
        'p@m': {'scope': 'user', 'version': '1.0', 'installPath': '/a'}}})
    rows = plugins.installed(cfg)
    assert [(r['key'], r['scope'], r['version'], r['path']) for r in rows] == [
        ('p@m', 'user', '1.0', '/a')]


@pytest.mark.xfail(strict=True, reason="plugins.py:199 and 221 join '' onto the working "
                   "directory, so a row with no installPath reports whatever skills/ or "
                   ".mcp.json is in the cwd")
def test_an_empty_install_path_reads_nothing_from_the_working_directory(tmp_path, monkeypatch):
    (tmp_path / 'skills' / 'x').mkdir(parents=True)
    (tmp_path / 'skills' / 'x' / 'SKILL.md').write_text('x', encoding='utf-8')
    (tmp_path / '.mcp.json').write_text('{}', encoding='utf-8')
    monkeypatch.chdir(tmp_path)
    assert plugins.contents('') == {}
    assert plugins.contents(None) == {}


@pytest.mark.parametrize('name', ['', '.'])
def test_names_that_resolve_to_the_marketplace_root_are_refused(review, name):
    assert plugins.review_plugin(name, 'm') is False
    assert review.gate == [] and review.confirms == []


def test_an_absolute_path_name_is_refused(review, tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'x.md').write_text('x', encoding='utf-8')
    assert plugins.review_plugin(str(outside), 'm') is False
    assert review.gate == [] and review.confirms == []


def test_a_three_segment_source_is_refused_before_the_cli(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    ran = []
    monkeypatch.setattr(plugins, '_cli', lambda *a, **k: ran.append(a) or (True, ''))
    ok, msg = plugins.add_marketplace('acme/tools/extra')
    assert ok is False and 'not an owner/repo' in msg
    assert ran == []
