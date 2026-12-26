"""R52 probes for the infra slice: `archeus/infra/paths.py` (task and mission worktree
resolution, the call directory, the run-directory file names) and
`archeus/infra/search/bm25.py` (the normalised lexical scorer). The database writer,
rows, retention, outbox, backup and artifact store are already covered line by line by
the existing suites (see the report for the line trace), so they get no probe here.
Only tmp_path and a monkeypatched ARCHEUS_HOME; no process, no network, no sleep.
"""

import pytest

from archeus.core.domain import ids
from archeus.infra import paths
from archeus.infra.search import bm25


@pytest.fixture
def home(tmp_path, monkeypatch):
    run = tmp_path / 'archeus'
    run.mkdir()
    monkeypatch.setenv('ARCHEUS_HOME', str(run))
    return run


@pytest.mark.parametrize('key', ['_mission', '_Mission', '_MISSION'])
def test_no_task_key_can_name_the_mission_worktree_in_any_case(home, key):
    with pytest.raises(ValueError, match='mission worktree'):
        paths.task_worktree(ids.new_id('project'), ids.new_id('mission'), key)


@pytest.mark.parametrize('key', ['CON.txt', 'nul', '..', 'a/b', 'x:stream', 'trailing.'])
def test_a_task_key_that_is_not_a_plain_file_name_is_refused(home, key):
    with pytest.raises(ValueError):
        paths.task_worktree(ids.new_id('project'), ids.new_id('mission'), key)


def test_a_task_key_that_is_not_text_is_refused_before_any_disk_read(home):
    with pytest.raises(ValueError, match='not a task key'):
        paths.task_worktree(ids.new_id('project'), ids.new_id('mission'), None)


def test_the_mission_worktree_falls_back_to_the_ulid_folder_when_no_legacy_one_exists(home):
    project, mission = ids.new_id('project'), ids.new_id('mission')
    got = paths.mission_worktree_path(project, mission)
    assert got == str(home / 'worktrees' / mission.split('_', 1)[1] / '_mission')


def test_an_existing_legacy_worktree_folder_is_the_one_returned(home):
    project, mission = ids.new_id('project'), ids.new_id('mission')
    legacy = home / 'worktrees' / project / mission / 'task-1'
    legacy.mkdir(parents=True)
    assert paths.task_worktree(project, mission, 'task-1') == str(legacy)


def test_a_file_where_the_ulid_worktree_folder_belongs_is_refused(home):
    project, mission = ids.new_id('project'), ids.new_id('mission')
    (home / 'worktrees').mkdir()
    (home / 'worktrees' / mission.split('_', 1)[1]).write_text('not a folder', encoding='utf-8')
    with pytest.raises(OSError, match='not a plain directory'):
        paths.task_worktree(project, mission, 'task-1')


def test_a_call_directory_is_named_after_its_route_decision_under_run_calls(home):
    rd = ids.new_id('route_decision')
    assert paths.call_dir(rd) == str(home / 'run' / 'calls' / rd)
    with pytest.raises(ValueError, match='route decision id'):
        paths.call_dir('../' + rd)


def test_a_fresh_call_directory_is_made_once_and_never_reused(home):
    rd = ids.new_id('route_decision')
    leaf = paths.fresh_call_dir(rd)
    assert (home / 'run' / 'calls' / rd).is_dir() and list((home / 'run' / 'calls' / rd).iterdir()) == []
    assert leaf == str(home / 'run' / 'calls' / rd)
    with pytest.raises(OSError):
        paths.fresh_call_dir(rd)


def test_a_file_where_the_calls_folder_belongs_refuses_and_creates_nothing_below_it(home):
    (home / 'run').mkdir()
    (home / 'run' / 'calls').write_text('a file, not a folder', encoding='utf-8')
    rd = ids.new_id('route_decision')
    with pytest.raises(OSError):
        paths.fresh_call_dir(rd)
    assert (home / 'run' / 'calls').read_text(encoding='utf-8') == 'a file, not a folder'


def test_the_run_directory_files_are_named_exactly(home):
    assert paths.run_dir() == str(home / 'run')
    assert paths.quarantine_log() == str(home / 'run' / 'isolation' / 'quarantine.jsonl')


def test_an_empty_corpus_scores_nothing_and_a_query_without_content_words_scores_zero():
    assert bm25.normalised('engine', {}) == {}
    got = bm25.normalised('the of and', {'a': 'the engine of the car', 'b': 'and so on'})
    assert got == {'a': (0.0, []), 'b': (0.0, [])}


def test_the_best_document_scores_one_and_the_others_stay_between_zero_and_one():
    docs = {'best': 'retention prune cursor retention prune',
            'mid': 'retention cursor and nothing else here',
            'none': 'an unrelated sentence about bread'}
    got = bm25.normalised('retention prune', docs)
    assert got['best'][0] == 1.0
    assert 0.0 < got['mid'][0] < 1.0
    assert got['none'] == (0.0, [])
    assert got['best'][1] == ['prune', 'retention']


def test_a_query_word_matches_across_case_and_accents():
    got = bm25.normalised('café', {'a': 'Le CAFÉ noir', 'b': 'tea only'})
    assert got['a'][1] == ['café']
    assert got['a'][0] == 1.0
