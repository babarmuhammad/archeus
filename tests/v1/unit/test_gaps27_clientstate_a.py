"""T-1820 - gap probes for claude_sessions/clientstate.py, bad input and boundaries.

Existing coverage this file does not repeat: tests/test_clientstate.py,
tests/test_gaps12_clientstate_a.py, tests/test_gaps21_clientstate_a.py and
tests/test_gaps6_claude_sessions_clientstate.py.

Probes, with the source lines each one leans on:

 1. :50-51        .claude.json holding a list reads as {} and the file stays
 2. :50           a BOM and CRLF in .claude.json still parse
 3. :50-51        a zero-byte .claude.json reads as {} and is not moved aside
 4. :61-62        projects of the wrong type is no project
 5. :64,74        an empty project path must not alias the cwd (defect)
 6. :84-93        missing counts and bool timestamps read as zero and blank
 7. :89,94        a non-numeric usageCount crashes the rollup (defect)
 8. :94           equal counts sort by name
 9. :137-141,175  a corrupt activity cache is moved aside and recomputed
10. :141          a fresh cache with non-dict hits is returned as-is (defect)
11. :218-233      history skips non-object lines, reads BOM and CRLF
12. :228          a non-string display crashes the history read (defect)
13. :219,233      None or blank query returns everything; limit 0 returns nothing
14. :232          newest-first is file order, not timestamp order (pinned)
15. :241-244      a corrupt roster is unrecognised and not quarantined
16. :246-247      workers of the wrong type is unrecognised
17. :249-250      no supervisorPid never asks the process table
18. :253          a worker entry that is not an object keeps only its id
19. :271-272      a corrupt team config is not moved aside and has no members
20. :273-276      members of the wrong type are []
21. :258-284      a BOM team config parses; teams and tasks are sorted
22. :297-298      a BOM-prefixed highwatermark reads as its number (defect)
23. :297-300      missing, empty and directory highwatermarks read blank
24. :328-344      _measure of an absent or empty tree is zeros
25. :342-344      a file dated at the epoch reports its real age (defect)
26. :50, jsonstore:47-66  an unreadable .claude.json is read as {} and never written

Seams: config dir is tmp_path; events.record is a no-op so the quarantine path
writes no event store; jsonstore's global state is reset per test. The one
OS-level fake is jsonstore's open(), which raises for .claude.json only.
"""

import json
import os
import time

import pytest

from claude_sessions import clientstate, config as _c, events, jsonstore, proc


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    d = tmp_path / 'cfg'
    d.mkdir()
    monkeypatch.setattr(_c, 'config_dir', str(d))
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [('', str(d))])
    monkeypatch.setattr(events, 'record', lambda *a, **k: None)
    monkeypatch.setattr(jsonstore, 'last_corruption', {})
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.chdir(tmp_path)
    return d


def _jsonl(path, objs):
    path.write_text('\n'.join(json.dumps(o) for o in objs) + '\n', encoding='utf-8')


# ── .claude.json ─────────────────────────────────────────────

def test_claude_json_holding_a_list_is_empty_and_left_in_place(cfg):
    """[:50-51, jsonstore:62-66] a list where a dict is expected reads as {}."""
    f = cfg / '.claude.json'
    f.write_text('[1, 2]', encoding='utf-8')
    assert clientstate.client_json(str(cfg)) == {}
    assert f.read_text(encoding='utf-8') == '[1, 2]'


def test_claude_json_with_bom_and_crlf_still_parses(cfg):
    """[:50, jsonstore:47] utf-8-sig and JSON whitespace tolerate BOM and CRLF."""
    (cfg / '.claude.json').write_bytes(b'\xef\xbb\xbf{\r\n  "projects": {}\r\n}\r\n')
    assert clientstate.client_json(str(cfg)) == {'projects': {}}


def test_empty_claude_json_is_empty_and_not_moved(cfg):
    """[:50-51, jsonstore:70-72] quarantine=False keeps a zero-byte file in place."""
    f = cfg / '.claude.json'
    f.write_bytes(b'')
    assert clientstate.client_json(str(cfg)) == {}
    assert f.exists() and f.stat().st_size == 0


@pytest.mark.parametrize('projects', [[], 'x', 7])
def test_projects_of_the_wrong_type_is_no_project(cfg, projects):
    """[:61-62] a non-dict projects section yields {} for any project."""
    (cfg / '.claude.json').write_text(json.dumps({'projects': projects}), encoding='utf-8')
    assert clientstate.project_state(str(cfg), cfgdir=str(cfg)) == {}


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/clientstate.py:64,74 - an empty '
                          'project path normalises to the working directory '
                          '(abspath of ""), so project_state("") returns the record '
                          'of whichever project is the cwd')
def test_an_empty_project_path_does_not_alias_the_working_directory(cfg):
    """[:64, :74] '' should name no project; _norm('') resolves to cwd."""
    (cfg / '.claude.json').write_text(
        json.dumps({'projects': {os.getcwd(): {'lastCost': 1}}}), encoding='utf-8')
    assert clientstate.project_state('', cfgdir=str(cfg)) == {}


def test_missing_counts_and_bool_timestamps_read_as_zero_and_blank(cfg):
    """[:84-93] a missing usageCount is 0; a bool timestamp (agentLastUsed) is blank."""
    (cfg / '.claude.json').write_text(json.dumps({
        'skillUsage': {'a': {}, 'b': {'usageCount': 0, 'lastUsedAt': True}},
        'agentLastUsed': {'c': True},
    }), encoding='utf-8')
    got = clientstate.usage_rollup(cfgdir=str(cfg))
    assert got['skills'] == [{'name': 'a', 'count': 0, 'last_used': ''},
                             {'name': 'b', 'count': 0, 'last_used': ''}]
    assert got['agents'] == [{'name': 'c', 'count': 0, 'last_used': ''}]


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/clientstate.py:89,94 - a '
                          'non-numeric usageCount reaches the sort key -r["count"] '
                          'and raises TypeError, taking the whole usage page down')
@pytest.mark.parametrize('count', ['3', None])
def test_a_non_numeric_usage_count_does_not_crash_the_rollup(cfg, count):
    """[:89, :94] usageCount is trusted as a number; a string or null breaks sort."""
    (cfg / '.claude.json').write_text(json.dumps(
        {'skillUsage': {'x': {'usageCount': count}, 'y': {'usageCount': 2}}}),
        encoding='utf-8')
    names = [r['name'] for r in clientstate.usage_rollup(cfgdir=str(cfg))['skills']]
    assert sorted(names) == ['x', 'y']


def test_equal_usage_counts_sort_by_name(cfg):
    """[:94] most-used first, ties broken by name ascending."""
    (cfg / '.claude.json').write_text(json.dumps({'skillUsage': {
        'zeta': {'usageCount': 2}, 'alpha': {'usageCount': 2}, 'mid': {'usageCount': 5}}}),
        encoding='utf-8')
    names = [r['name'] for r in clientstate.usage_rollup(cfgdir=str(cfg))['skills']]
    assert names == ['mid', 'alpha', 'zeta']


# ── activity cache ───────────────────────────────────────────

def test_a_corrupt_activity_cache_is_moved_aside_and_recomputed(cfg):
    """[:137, jsonstore:70-84, :175] a truncated cache is kept as .corrupt-* and rebuilt."""
    cache = cfg / 'archeus-activity.json'
    cache.write_text('{"at": 1, "hits": ', encoding='utf-8')
    assert clientstate.hook_activity(str(cfg)) == {'sessions': 0, 'hits': {}}
    assert len(list(cfg.glob('archeus-activity.json.corrupt-*'))) == 1
    assert json.loads(cache.read_text(encoding='utf-8'))['sessions'] == 0


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/clientstate.py:141 - a fresh cache '
                          'is returned without checking hits is a dict, so a '
                          'hand-edited list comes back as the result')
def test_a_fresh_cache_with_wrong_typed_hits_is_not_returned_as_is(cfg):
    """[:139-141] the cache hit path must honour the documented dict shape."""
    (cfg / 'archeus-activity.json').write_text(json.dumps(
        {'at': time.time(), 'sessions': 3, 'hits': []}), encoding='utf-8')
    assert isinstance(clientstate.hook_activity(str(cfg))['hits'], dict)


# ── history.jsonl ────────────────────────────────────────────

def test_prompt_history_skips_non_object_lines_and_reads_bom_and_crlf(cfg):
    """[:222, transcripts:48-55] a BOM on the first line and CRLF endings parse;
    arrays, scalars, nulls, blanks and garbage are skipped."""
    obj = json.dumps({'display': 'kept one', 'sessionId': 's', 'timestamp': 1})
    body = '\r\n'.join([obj, '[1,2]', '7', 'null', '', 'not json']) + '\r\n'
    (cfg / 'history.jsonl').write_bytes(b'\xef\xbb\xbf' + body.encode('utf-8'))
    got = clientstate.prompt_history(cfgdir=str(cfg))
    assert [r['text'] for r in got] == ['kept one']


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/clientstate.py:223,228 - a history '
                          'line whose display is not a string is sliced with [:400] '
                          'and the whole history read raises TypeError')
def test_a_non_string_display_does_not_break_the_history(cfg):
    """[:223, :228] display is trusted as text; a number must be skipped, not sliced."""
    _jsonl(cfg / 'history.jsonl', [{'display': 42, 'timestamp': 1},
                                   {'display': 'ok', 'timestamp': 2}])
    assert [r['text'] for r in clientstate.prompt_history(cfgdir=str(cfg))] == ['ok']


def test_empty_or_none_query_returns_everything_and_limit_zero_nothing(cfg):
    """[:219, :233] a None or blank query matches all; limit 0 yields []."""
    _jsonl(cfg / 'history.jsonl', [{'display': f'p{i}', 'timestamp': i} for i in range(3)])
    assert len(clientstate.prompt_history(None, cfgdir=str(cfg))) == 3
    assert len(clientstate.prompt_history('   ', cfgdir=str(cfg))) == 3
    assert clientstate.prompt_history('', limit=0, cfgdir=str(cfg)) == []


def test_newest_first_is_file_order_not_timestamp_order(cfg):
    """[:232] pins the contract: the file is taken as oldest-first and reversed.
    Timestamps are carried through but not sorted on, so an out-of-order file
    returns file order."""
    _jsonl(cfg / 'history.jsonl', [{'display': 'a', 'timestamp': 5},
                                   {'display': 'b', 'timestamp': 9},
                                   {'display': 'c', 'timestamp': 1}])
    got = clientstate.prompt_history(cfgdir=str(cfg))
    assert [r['text'] for r in got] == ['c', 'b', 'a']


# ── daemon roster ────────────────────────────────────────────

def test_a_corrupt_roster_is_unrecognised_and_not_moved_aside(cfg):
    """[:241-244] roster.json is read with quarantine=False and stays where it is."""
    (cfg / 'daemon').mkdir()
    f = cfg / 'daemon' / 'roster.json'
    f.write_text('{"workers": ', encoding='utf-8')
    assert clientstate.daemon_roster(str(cfg)) == {
        'running': False, 'workers': [], 'recognised': False}
    assert f.exists()
    assert not list((cfg / 'daemon').glob('roster.json.corrupt-*'))


@pytest.mark.parametrize('workers', [[], 'x', None])
def test_workers_of_the_wrong_type_is_unrecognised(cfg, workers):
    """[:246-247] anything but a dict of workers reads as not recognised."""
    (cfg / 'daemon').mkdir()
    (cfg / 'daemon' / 'roster.json').write_text(
        json.dumps({'supervisorPid': 1, 'workers': workers}), encoding='utf-8')
    got = clientstate.daemon_roster(str(cfg))
    assert got['recognised'] is False and got['workers'] == []


def test_no_supervisor_pid_never_asks_the_process_table(cfg, monkeypatch):
    """[:249-250] bool(None) short-circuits; pid_alive is not called."""
    asked = []
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: asked.append(pid) or True)
    (cfg / 'daemon').mkdir()
    (cfg / 'daemon' / 'roster.json').write_text(
        json.dumps({'supervisorPid': None, 'workers': {'w1': {}}}), encoding='utf-8')
    got = clientstate.daemon_roster(str(cfg))
    assert got['running'] is False and asked == []


def test_a_worker_entry_that_is_not_an_object_keeps_only_its_id(cfg):
    """[:253] a scalar worker value becomes {'id': k} and nothing else."""
    (cfg / 'daemon').mkdir()
    (cfg / 'daemon' / 'roster.json').write_text(
        json.dumps({'supervisorPid': None, 'workers': {'w1': 'busy'}}), encoding='utf-8')
    got = clientstate.daemon_roster(str(cfg))
    assert got['workers'] == [{'id': 'w1'}] and got['recognised'] is True


# ── teams and tasks ──────────────────────────────────────────

def test_a_corrupt_team_config_is_not_moved_aside_and_has_no_members(cfg):
    """[:271-272] config.json is read with quarantine=False; members falls to []."""
    team = cfg / 'teams' / 'alpha'
    team.mkdir(parents=True)
    (team / 'config.json').write_text('{"members": [', encoding='utf-8')
    got = clientstate.teams(str(cfg))
    assert got['teams'] == [{'name': 'alpha', 'members': [], 'inboxes': []}]
    assert (team / 'config.json').exists()
    assert not list(team.glob('config.json.corrupt-*'))


@pytest.mark.parametrize('members', [{'a': 1}, 'x', None])
def test_members_of_the_wrong_type_are_empty(cfg, members):
    """[:273-274] a non-list members value is []."""
    team = cfg / 'teams' / 'alpha'
    team.mkdir(parents=True)
    (team / 'config.json').write_text(json.dumps({'members': members}), encoding='utf-8')
    assert clientstate.teams(str(cfg))['teams'][0]['members'] == []


def test_bom_team_config_parses_and_teams_and_tasks_are_sorted(cfg):
    """[:258-284] BOM config parses; names come back sorted, not in creation order."""
    for name in ['zed', 'alpha']:
        d = cfg / 'teams' / name
        d.mkdir(parents=True)
        (d / 'config.json').write_bytes(
            b'\xef\xbb\xbf' + json.dumps({'members': [{'name': 'm'}]}).encode('utf-8'))
    for name in ['b-session', 'a-session']:
        (cfg / 'tasks' / name).mkdir(parents=True)
    got = clientstate.teams(str(cfg))
    assert [t['name'] for t in got['teams']] == ['alpha', 'zed']
    assert got['teams'][0]['members'] == [{'name': 'm'}]
    assert [t['session'] for t in got['tasks']] == ['a-session', 'b-session']
    assert got['recognised'] is True


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/clientstate.py:297-298 - _read_small '
                          'opens utf-8 rather than utf-8-sig and strip() does not remove '
                          'U+FEFF, so a BOM-prefixed highwatermark leaks into the value')
def test_a_bom_prefixed_highwatermark_reads_as_its_number(cfg):
    """[:297-298] a BOM in a text counter file must not become part of the value."""
    d = cfg / 'tasks' / 'sess'
    d.mkdir(parents=True)
    (d / '.highwatermark').write_bytes(b'\xef\xbb\xbf42\n')
    assert clientstate.teams(str(cfg))['tasks'] == [{'session': 'sess', 'highwater': '42'}]


def test_missing_empty_or_directory_highwatermark_reads_blank(cfg):
    """[:297-300] absent, empty and unopenable (a directory) all read as ''."""
    for name in ['missing', 'empty', 'dirty']:
        (cfg / 'tasks' / name).mkdir(parents=True)
    (cfg / 'tasks' / 'empty' / '.highwatermark').write_bytes(b'')
    (cfg / 'tasks' / 'dirty' / '.highwatermark').mkdir()
    got = clientstate.teams(str(cfg))['tasks']
    assert got == [{'session': 'dirty', 'highwater': ''},
                   {'session': 'empty', 'highwater': ''},
                   {'session': 'missing', 'highwater': ''}]


# ── disk measure ─────────────────────────────────────────────

def test_measure_of_an_absent_or_empty_tree_is_zero(cfg):
    """[:328-344] an absent or empty tree measures (0, 0, 0), no exception."""
    (cfg / 'empty').mkdir()
    assert clientstate._measure(str(cfg / 'absent')) == (0, 0, 0)
    assert clientstate._measure(str(cfg / 'empty')) == (0, 0, 0)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/clientstate.py:342-344 - oldest '
                          'starts at 0.0 and "if oldest" treats it as unset, so a file '
                          'dated at the epoch reports oldest_days 0 instead of its age')
def test_a_file_dated_at_the_epoch_reports_its_real_age(cfg):
    """[:342-344] mtime 0 is a valid date; its age is tens of thousands of days."""
    d = cfg / 'projects' / 'p'
    d.mkdir(parents=True)
    f = d / 's.jsonl'
    f.write_text('x', encoding='utf-8')
    os.utime(f, (0, 0))
    assert clientstate._measure(str(cfg / 'projects'))[2] > 20000


# ── never write what it could not read ───────────────────────

def test_an_unreadable_claude_json_is_read_as_empty_and_never_written(cfg, monkeypatch):
    """[:50, jsonstore:57-60] a PermissionError on .claude.json reads as {}; the
    later cache write and usage read leave the user's file byte-for-byte alone."""
    f = cfg / '.claude.json'
    original = b'{"projects": {}, "skillUsage": {"x": {"usageCount": 1}}}'
    f.write_bytes(original)
    real_open = open
    target = os.path.abspath(str(f))

    def fake_open(path, *a, **k):
        if os.path.abspath(str(path)) == target:
            raise PermissionError(13, 'locked')
        return real_open(path, *a, **k)

    monkeypatch.setattr(jsonstore, 'open', fake_open, raising=False)
    assert clientstate.client_json(str(cfg)) == {}
    assert target in jsonstore.unreadable
    clientstate.usage_rollup(cfgdir=str(cfg))
    clientstate.hook_activity(str(cfg), refresh=True)
    assert f.read_bytes() == original
    assert not list(cfg.glob('.claude.json.corrupt-*'))
