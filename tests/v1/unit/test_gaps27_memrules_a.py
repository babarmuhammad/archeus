"""T-1816: claude_sessions/memrules.py malformed-input, type, ordering and containment probes.

Lines leaned on are named in each probe docstring. Strict xfails name the defect
as file:line. Seams: config.load_settings and config.log are replaced; every
write lands under tmp_path.
"""

import os
import random
from types import SimpleNamespace

import pytest

from claude_sessions import config, memrules


@pytest.fixture(autouse=True)
def rules_on(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda: {'memory_rules': True})


def _ent(name, module='pkg', files=('pkg/a.py',), **kw):
    e = {'name': name, 'type': 'component', 'repo': 'r', 'module': module,
         'summary': 's', 'source_files': list(files), 'valid': True}
    e.update(kw)
    return e


def _mem(entities):
    return {'entities': entities, 'relations': [], 'summaries': {}}


def _rules(tmp_path):
    return tmp_path / '.claude' / 'rules'


def _glob(entities, module=''):
    return memrules._unit_glob(entities, module)


def test_empty_memory_writes_nothing(tmp_path):
    """memrules.py:125 and :130: an empty graph returns no names and leaves the rules folder empty."""
    assert memrules.sync_rules(str(tmp_path), None, {}) == []
    assert list(_rules(tmp_path).iterdir()) == []


def test_missing_memory_rules_setting_defaults_to_enabled(monkeypatch, tmp_path):
    """memrules.py:121: a settings dict without the key still writes rules, the default is True."""
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    assert memrules.sync_rules(str(tmp_path), None, _mem([_ent('A'), _ent('B')])) == [
        memrules.rule_filename('r', 'pkg')]


def test_none_summaries_mapping_is_tolerated(tmp_path):
    """memrules.py:142: summaries=None goes through `or {}`; the rule is written with a bare header."""
    mem = {'entities': [_ent('A'), _ent('B')], 'relations': [], 'summaries': None}
    names = memrules.sync_rules(str(tmp_path), None, mem)
    body = (_rules(tmp_path) / names[0]).read_text(encoding='utf-8')
    assert names == [memrules.rule_filename('r', 'pkg')]
    assert '# r/pkg\n' in body


def test_rules_folder_that_is_a_regular_file_returns_empty_and_logs(monkeypatch, tmp_path):
    """memrules.py:132 makedirs(exist_ok=True) fails on a file in the way; :162-164 log and return []."""
    (tmp_path / '.claude').mkdir()
    (tmp_path / '.claude' / 'rules').write_text('not a folder', encoding='utf-8')
    logged = []
    monkeypatch.setattr(config, 'log', SimpleNamespace(exception=lambda *a, **k: logged.append(a)))
    assert memrules.sync_rules(str(tmp_path), None, _mem([_ent('A'), _ent('B')])) == []
    assert logged
    assert (tmp_path / '.claude' / 'rules').read_text(encoding='utf-8') == 'not a folder'


def test_bom_prefixed_rule_is_replaced_by_the_clean_body(tmp_path):
    """memrules.py:148 reads utf-8 without a signature, so a BOM-led file differs from the body and is rewritten at :152-153."""
    ents = [_ent('A'), _ent('B')]
    expected = memrules.render_rule('r', 'pkg', '', ents, [])
    _rules(tmp_path).mkdir(parents=True)
    name = memrules.rule_filename('r', 'pkg')
    (_rules(tmp_path) / name).write_bytes(b'\xef\xbb\xbf' + expected.encode('utf-8'))
    memrules.sync_rules(str(tmp_path), None, _mem(ents))
    assert (_rules(tmp_path) / name).read_text(encoding='utf-8') == expected


def test_crlf_rule_file_reads_back_as_the_rendered_body(tmp_path):
    """memrules.py:146-151: text-mode compare folds CRLF on Windows and keeps it elsewhere; either way the file ends as the rendered body."""
    ents = [_ent('A'), _ent('B')]
    expected = memrules.render_rule('r', 'pkg', '', ents, [])
    _rules(tmp_path).mkdir(parents=True)
    name = memrules.rule_filename('r', 'pkg')
    (_rules(tmp_path) / name).write_bytes(expected.replace('\n', '\r\n').encode('utf-8'))
    memrules.sync_rules(str(tmp_path), None, _mem(ents))
    assert (_rules(tmp_path) / name).read_text(encoding='utf-8') == expected


def test_entity_lines_and_unit_order_follow_input_order(tmp_path):
    """memrules.py:101-103 renders entities in input order; :128-134 keeps units in first-seen order; :154 returns that order."""
    ents = [_ent('Zed', module='zz'), _ent('Zed2', module='zz'),
            _ent('Amy', module='aa'), _ent('Amy2', module='aa')]
    names = memrules.sync_rules(str(tmp_path), None, _mem(ents))
    assert names == [memrules.rule_filename('r', 'zz'), memrules.rule_filename('r', 'aa')]
    body = (_rules(tmp_path) / names[1]).read_text(encoding='utf-8')
    assert [ln for ln in body.splitlines() if ln.startswith('- ')] == [
        '- Amy (component) — s', '- Amy2 (component) — s']


def test_unit_that_drops_below_two_entities_loses_its_rule(tmp_path):
    """memrules.py:135-136 skips a one-entity unit and :156-161 prunes the rule file it left behind."""
    _rules(tmp_path).mkdir(parents=True)
    stale = _rules(tmp_path) / memrules.rule_filename('r', 'solo')
    stale.write_text('old', encoding='utf-8')
    assert memrules.sync_rules(str(tmp_path), None, _mem([_ent('A', module='solo')])) == []
    assert not stale.exists()


def test_hostile_repo_and_module_names_stay_inside_the_rules_folder(tmp_path):
    """memrules.py:24 and :28 reduce separators and dots to '_'; :144 joins only that name, so nothing is written outside .claude/rules."""
    ents = [_ent('A', module='../../pwn', files=('x/a.py',), repo='..\\..\\evil'),
            _ent('B', module='../../pwn', files=('x/b.py',), repo='..\\..\\evil')]
    names = memrules.sync_rules(str(tmp_path), None, _mem(ents))
    assert len(names) == 1
    assert not any(sep in names[0] for sep in ('/', '\\', os.sep))
    assert os.listdir(tmp_path) == ['.claude']
    assert os.listdir(_rules(tmp_path)) == names


def test_rule_filename_drops_separators_and_blank_parts_become_root():
    """memrules.py:23-24 keeps only [A-Za-z0-9_-], strips edge underscores, and falls back to 'root' when nothing is left."""
    assert memrules.rule_filename('../..', '/etc/passwd') == 'archeus-mem-root-etc_passwd.md'
    assert memrules.rule_filename('..', '\\\\') == 'archeus-mem-root-root.md'


def test_missing_repo_and_module_keys_name_the_rule_root(tmp_path):
    """memrules.py:126-128 read repo and module with '' defaults; :24 turns the blank into 'root'."""
    ents = [{'name': 'A', 'type': 'component', 'summary': 's', 'source_files': ['a/x.py'], 'valid': True},
            {'name': 'B', 'type': 'component', 'summary': 's', 'source_files': ['a/y.py'], 'valid': True}]
    assert memrules.sync_rules(str(tmp_path), None, _mem(ents)) == ['archeus-mem-root-root.md']


def test_none_and_blank_source_entries_fall_back_to_module_scope():
    """memrules.py:45-48 skips a None list and blank entries; a None entry stringifies to 'None' whose dirname is '', so :57 skips the common prefix and :77-78 use the module."""
    assert _glob([{'source_files': None}], 'pkg') == 'pkg/**'
    assert _glob([{'source_files': ['', None]}], 'pkg') == 'pkg/**'
    assert _glob([{'source_files': ['', None]}], '') == '*'


def test_source_files_as_a_bare_string_falls_back_to_module_scope():
    """memrules.py:45 iterates a bare string character by character; each dirname is '', so :77-78 answer with the module."""
    assert _glob([{'source_files': 'pkg/sub/a.py'}], 'pkg') == 'pkg/**'


def test_non_string_source_entries_fall_back_to_module_scope():
    """memrules.py:48,55 stringify each entry; numbers have no directory, so the module fallback at :77-78 answers."""
    assert _glob([{'source_files': [1, 2.5]}], 'pkg') == 'pkg/**'


def test_glob_ignores_file_order_and_duplicates():
    """memrules.py:44-62 builds a set of directories and takes the segment-wise prefix, so order and repeats cannot change the glob."""
    files = ['claude_sessions/web/a.js', 'claude_sessions/web/b.js', 'claude_sessions/web/sub/c.js']
    shuffled = list(files) * 2
    random.Random(7).shuffle(shuffled)
    assert _glob([{'source_files': files}], '') == 'claude_sessions/web/**'
    assert _glob([{'source_files': shuffled}], '') == 'claude_sessions/web/**'


def test_module_with_surrounding_slashes_is_trimmed():
    """memrules.py:63 strips slashes from the module before it becomes the glob at :78."""
    assert _glob([{'source_files': ['a/x.py']}, {'source_files': ['b/y.py']}], '/pkg/') == 'pkg/**'


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/memrules.py:125 null entities raise TypeError outside the try at :131')
def test_null_entities_list_does_not_raise(tmp_path):
    """memrules.py:125 iterates mem.get('entities') directly; :131 opens the try after that line, so a null value raises instead of returning []."""
    assert memrules.sync_rules(str(tmp_path), None, {'entities': None}) == []


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/memrules.py:126 e.get on a non-dict row runs before the try at :131, so one junk row aborts the sync')
def test_non_dict_entity_row_is_skipped_and_others_still_write(tmp_path):
    """memrules.py:126-128 call e.get on every row before the try at :131; a string row raises AttributeError."""
    ents = ['junk', _ent('A'), _ent('B')]
    assert memrules.sync_rules(str(tmp_path), None, _mem(ents)) == [memrules.rule_filename('r', 'pkg')]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/memrules.py:143 mem.get("relations", []) passes None to render_rule, whose loop at :105 raises inside the try and the handler at :162 returns []; :142 uses "or {}" for the same case')
def test_null_relations_do_not_abort_the_sync(tmp_path):
    """memrules.py:143 and :105: relations=None makes the comprehension at :105 raise inside the try, so the whole sync is dropped."""
    mem = {'entities': [_ent('A'), _ent('B')], 'relations': None, 'summaries': {}}
    assert memrules.sync_rules(str(tmp_path), None, mem) == [memrules.rule_filename('r', 'pkg')]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/memrules.py:134-135 the two-entity floor counts rows, so one entity listed twice writes a rule')
def test_one_entity_listed_twice_is_not_a_unit(tmp_path):
    """memrules.py:128 and :134-135: duplicate rows count toward len(ents) >= 2, yielding a rule for one entity, which :118 says must not exist."""
    twin = _ent('A')
    assert memrules.sync_rules(str(tmp_path), None, _mem([twin, dict(twin)])) == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/memrules.py:146-154 an OSError on one unit reaches the outer handler at :162 and every later unit is lost')
def test_directory_at_one_rule_path_does_not_block_other_units(tmp_path):
    """memrules.py:146-154 and :162-164: open(p, 'w') on a directory raises OSError; the handler sits outside the per-unit loop, so the next unit is never reached. :118 calls the sync best-effort."""
    _rules(tmp_path).mkdir(parents=True)
    (_rules(tmp_path) / memrules.rule_filename('r', 'aaa')).mkdir()
    ents = [_ent('A', module='aaa'), _ent('B', module='aaa'), _ent('C', module='zzz'), _ent('D', module='zzz')]
    assert memrules.rule_filename('r', 'zzz') in memrules.sync_rules(str(tmp_path), None, _mem(ents))


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/memrules.py:137 a non-string module raises TypeError in rule_filename, and the handler at :162 drops every later unit')
def test_non_string_module_does_not_block_other_units(tmp_path):
    """memrules.py:24 and :137: re.sub raises TypeError on an int module; :162 swallows it and the good unit after it is lost."""
    ents = [_ent('A', module=7), _ent('B', module=7), _ent('C', module='good'), _ent('D', module='good')]
    assert memrules.rule_filename('r', 'good') in memrules.sync_rules(str(tmp_path), None, _mem(ents))


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/memrules.py:63-64,78 the module is trimmed but not separator-normalised, unlike file paths at :55, so a backslash module reaches the glob')
def test_backslash_module_gives_a_forward_slash_glob():
    """memrules.py:55 normalises file separators; :63 does not normalise the module, which becomes the glob at :78."""
    assert _glob([{'source_files': ['a/x.py']}, {'source_files': ['b/y.py']}], 'claude_sessions\\ui') == 'claude_sessions/ui/**'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/memrules.py:55,63-78 nothing rejects ".." segments, so the glob can point outside the project')
@pytest.mark.parametrize(('entities', 'module'), [
    ([{'source_files': ['a/x.py']}, {'source_files': ['b/y.py']}], '../../outside'),
    ([{'source_files': ['../outside/a.py']}, {'source_files': ['../outside/b.py']}], ''),
])
def test_glob_never_contains_a_parent_segment(entities, module):
    """memrules.py:55 keeps '..' from file paths and :63 keeps it from the module; both reach the glob at :66-78."""
    assert '..' not in _glob(entities, module).split('/')


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/memrules.py:65-76 a sample whose common prefix lies outside the module returns that outside tree, so the rule never covers its own module')
def test_sample_outside_the_module_still_scopes_the_module():
    """memrules.py:74 widens only when the prefix starts with the module; a disjoint prefix is returned unchanged at :76."""
    assert _glob([{'source_files': ['other/a.py']}, {'source_files': ['other/b.py']}], 'pkg') == 'pkg/**'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/memrules.py:24,28 rule_filename has no length cap, so a long module name exceeds the 255-byte file name limit')
def test_rule_filename_fits_a_common_name_limit():
    """memrules.py:24 and :28: _sanitize and rule_filename never cap length."""
    assert len(memrules.rule_filename('repo', 'x' * 300).encode('utf-8')) <= 255
