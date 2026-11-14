"""T-1676: claude_sessions/clientstate.py gap probes.

Eight probes for branches no test pinned: exact age-label boundaries, usage
sections and timestamps of the wrong shape in the hand-editable .claude.json,
the prompt-history limit and 400-character cut, a project key with a trailing
separator, the 64-character highwatermark cap, a stray file under teams/, and a
hand-edited activity cache with a non-numeric stamp.

Already pinned elsewhere and not repeated: test_clientstate.py (project lookup,
usage ordering, millisecond stamps, prompt search and order, empty roster,
teams not in use, task dirs, disk report), test_gaps6_claude_sessions_clientstate.py
(hook_activity TTL, scope, caches, newest files, hit folding, malformed projects)
and test_gaps12_clientstate_a.py (disk_report stores, totals, vanished files).
"""

import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from harness import Sandbox
from claude_sessions import clientstate, hooks


@pytest.fixture
def acct(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    d = tmp_path / 'cfg'
    d.mkdir(exist_ok=True)
    monkeypatch.setattr(hooks, 'settings_path', str(d / 'settings.json'))
    return d


def _client_json(d, payload):
    (d / '.claude.json').write_text(json.dumps(payload), encoding='utf-8')


def test_age_labels_break_at_their_exact_boundaries(acct, monkeypatch):
    now = 1700000000
    monkeypatch.setattr(clientstate, 'time', SimpleNamespace(time=lambda: now))
    cases = {'s89': 89, 's90': 90, 's5399': 5399, 's5400': 5400,
             's172799': 172799, 's172800': 172800, 'future': -3600}
    _client_json(acct, {'skillUsage': {k: {'usageCount': 1,
                                           'lastUsedAt': (now - secs) * 1000}
                                       for k, secs in cases.items()}})
    got = {r['name']: r['last_used']
           for r in clientstate.usage_rollup(str(acct))['skills']}
    assert got == {'s89': 'now', 's90': '1m', 's5399': '89m', 's5400': '1h',
                   's172799': '47h', 's172800': '2d', 'future': 'now'}


@pytest.mark.xfail(strict=True, reason=(
    'clientstate.py:86 rows() iterates the usage section without a mapping check; '
    'project_state (clientstate.py:65) guards the same hand-edited shape with isinstance'))
def test_a_usage_section_of_the_wrong_shape_is_empty_not_a_crash(acct):
    _client_json(acct, {'skillUsage': ['caveman']})
    got = clientstate.usage_rollup(str(acct))
    assert got['skills'] == []


@pytest.mark.xfail(strict=True, reason=(
    'clientstate.py:198 _age does ms / 1000.0 on a non-number lastUsedAt, '
    'reached from clientstate.py:92; the module docstring promises unrecognised '
    'shapes are reported, not crashed on'))
def test_a_usage_timestamp_that_is_not_a_number_is_unreadable_not_a_crash(acct):
    _client_json(acct, {'skillUsage': {'s': {'usageCount': 1,
                                             'lastUsedAt': 'yesterday'}}})
    got = clientstate.usage_rollup(str(acct))
    assert [r['name'] for r in got['skills']] == ['s']
    assert got['skills'][0]['last_used'] == ''


def test_prompt_history_limit_keeps_the_newest_and_cuts_text_at_400(acct):
    lines = [{'display': 'p%d' % i, 'timestamp': i} for i in range(1, 6)]
    lines.append({'display': 'L' * 500, 'timestamp': 6})
    (acct / 'history.jsonl').write_text(
        '\n'.join(json.dumps(x) for x in lines) + '\n', encoding='utf-8')
    got = clientstate.prompt_history(limit=2, cfgdir=str(acct))
    assert [r['text'] for r in got] == ['L' * 400, 'p5']
    assert [r['ts'] for r in got] == [6, 5]


def test_a_project_key_with_a_trailing_separator_still_matches(acct, tmp_path):
    project = tmp_path / 'proj'
    key = str(project).replace('\\', '/')
    _client_json(acct, {'projects': {key: {'lastCost': 1.5}}})
    assert clientstate.project_state(str(project) + os.sep, str(acct)) == {'lastCost': 1.5}


@pytest.mark.xfail(strict=True, reason=(
    'clientstate.py:138 float(cache["at"]) raises ValueError on a hand-edited '
    'non-numeric stamp; jsonstore.load only checks the top-level type'))
def test_a_hand_edited_activity_cache_with_a_non_numeric_stamp_is_not_a_crash(acct):
    (acct / 'archeus-activity.json').write_text(
        json.dumps({'at': 'soon', 'sessions': 3, 'hits': {}}), encoding='utf-8')
    got = clientstate.hook_activity(str(acct))
    assert got['sessions'] == 0 and got['hits'] == {}


def test_read_small_caps_a_long_highwatermark_at_64_characters(acct):
    (acct / 'tasks' / 'sid-a').mkdir(parents=True)
    (acct / 'tasks' / 'sid-a' / '.highwatermark').write_text(
        '7' * 100 + '\n', encoding='utf-8')
    got = clientstate.teams(str(acct))
    assert got['tasks'] == [{'session': 'sid-a', 'highwater': '7' * 64}]


@pytest.mark.xfail(strict=True, reason=(
    'clientstate.py:286 _listdir keeps *.json files, and teams() at clientstate.py:266 '
    'turns every name into a team; a team is a directory holding config.json'))
def test_a_stray_json_file_in_teams_is_not_reported_as_a_team(acct):
    (acct / 'teams').mkdir()
    (acct / 'teams' / 'notes.json').write_text('{}', encoding='utf-8')
    got = clientstate.teams(str(acct))
    assert got['teams'] == []
    assert got['recognised'] is False
