"""T-1771: branches of archeus/core/knowledge/ingest.py and passes.py that the
existing gaps suites do not pin.

Probes, with the source line each one leans on:
- ingest.py:35 `ln.startswith('# ')` is the only heading form: `## Sub` is not a title.
- ingest.py:34 the date comes from the file's basename only: a date in a directory name is not the meeting's.
- ingest.py:40-44 with `allow_undated`, a date-looking text that is not a real date should be imported undated, not refused (strict xfail: the date check raises instead).
- passes.py:130-132 two blank entity names must be reported as blank, not as duplicates of each other (strict xfail: both key to None).
- passes.py:129-131 entity duplicates compare by `K.key`, so spelling and case do not make a new entity.
- passes.py:136-138 a blank decision statement is named by its index.
- passes.py:141-143 a blank lesson title is named by its index.
- passes.py:146-150 only a `supersede` without a title is a problem; `keep` and `flag` are not.

No database, no clock, no network, no OS-specific call: real tmp files, the artifact store faked at the `ingest.artifacts` seam.
"""

import hashlib

import pytest

from archeus.core.knowledge import ingest, passes


class _Artifacts:
    def put(self, data):
        return hashlib.sha256(data).hexdigest()


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(ingest, 'artifacts', _Artifacts())


def _write(path, data):
    path.write_bytes(data)
    return str(path)


def test_a_second_level_heading_is_not_the_title(store, tmp_path):
    p = _write(tmp_path / 'sync-2026-05-04.md', b'## Sub\nnotes\n')
    assert ingest.read_notes(p)['name'] == 'sync'


def test_a_date_in_a_directory_name_is_not_the_meetings_date(store, tmp_path):
    d = tmp_path / 'sync-2026-05-04'
    d.mkdir()
    p = _write(d / 'notes.md', b'# Sync\nno date in the file\n')
    with pytest.raises(ValueError, match='no date'):
        ingest.read_notes(p)
    assert ingest.read_notes(p, allow_undated=True)['held_at'] is None


@pytest.mark.xfail(strict=True, reason='defect: archeus/core/knowledge/ingest.py:40-44 an '
                   'impossible date in the text is refused even with allow_undated, '
                   'where the opt-in promises an undated import')
def test_allow_undated_imports_a_file_whose_only_date_is_impossible(store, tmp_path):
    p = _write(tmp_path / 'notes.md', b'# Sync\nkickoff 2026-02-30\n')
    assert ingest.read_notes(p, allow_undated=True)['held_at'] is None


def test_entities_that_differ_only_in_case_and_spacing_are_one_entity():
    ents = {'entities': [
        {'name': 'Core Loop', 'kind': 'module', 'summary': 'a'},
        {'name': '  core   loop ', 'kind': 'module', 'summary': 'b'}]}
    (problem,) = passes.check_knowledge(ents)
    assert problem == "entity '  core   loop ' is listed twice"


@pytest.mark.xfail(strict=True, reason='defect: archeus/core/knowledge/passes.py:130-132 two '
                   'blank entity names both key to None, so the second is reported as a '
                   'duplicate of the first')
def test_two_blank_entity_names_are_blank_and_not_duplicates():
    ents = {'entities': [
        {'name': ' ', 'kind': 'module', 'summary': 'a'},
        {'name': '', 'kind': 'module', 'summary': 'b'}]}
    assert passes.check_knowledge(ents) == ['entities[0].name is blank',
                                            'entities[1].name is blank']


def test_a_blank_decision_statement_is_named_by_its_index():
    ok = {'statement': 'Ship dark-first'}
    assert passes.check_decisions({'decisions': [ok, {'statement': '  '}, ok]}) == [
        'decisions[1].statement is blank']


def test_a_blank_lesson_title_is_named_by_its_index():
    good = {'title': 'Pin it', 'text': 'x', 'outcome': 'worked'}
    assert passes.check_lessons({'lessons': [good, dict(good, title='')]}) == [
        'lessons[1].title is blank']


def test_only_a_supersede_without_a_title_is_a_problem():
    items = [
        {'id': 'a', 'verdict': 'supersede', 'title': None},
        {'id': 'b', 'verdict': 'keep'},
        {'id': 'c', 'verdict': 'flag', 'title': ''},
        {'id': 'd', 'verdict': 'supersede', 'title': 'Fixed'},
        {'id': 'e', 'verdict': 'supersede', 'title': ' '}]
    assert passes.check_consolidation({'items': items}) == [
        'items[0]: a supersede has no title', 'items[4]: a supersede has no title']
