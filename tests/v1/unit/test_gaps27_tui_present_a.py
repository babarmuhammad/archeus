"""T-1802: branches of archeus/cli/tui/present.py not pinned by the existing present tests:
explain_state reasons (lines 104-152), state_sentence (89-97), ago's UTC offset read
(167-174) and edge_words for a relations edge with no rel (252-258). Pure functions on
plain dicts; no terminal, Core, subprocess or network.

Probes, one per source branch:
1. present.py:110-116  planning_blocked: policy wins; questions joined with '; '; no questions
                       gives 'Planning is blocked (kind).'
2. present.py:128-134  route: an explanation replaces the result word; unblock_at is appended;
                       with no explanation the result word is shown
3. present.py:135-141  execution: stop_reason is preferred over exit_reason; the state label
                       is lower-cased
4. present.py:142-148  verification: only checks whose result is neither pass nor skip are named
5. present.py:104-108  COMPLETED and CANCELLED say their fixed sentence; present.py:152 says
                       'No recorded reason.' when no row explains the state
6. present.py:89-97    state_sentence: singular and plural counts on both halves
7. present.py:169-174  ago reads a '+hh:mm' offset as UTC, not only a 'Z' suffix
8. present.py:255-256  edge_words: a relations.* field with no rel is shown as the word 'None'
   (strict xfail; the module's own convention shows a missing value as missing, see
   present.py:55-56 and resource_line)
"""

import datetime

import pytest

from archeus.cli.tui import present as P

NOW = datetime.datetime(2026, 9, 29, 12, 0, tzinfo=datetime.timezone.utc).timestamp() * 1000
OF = {'kind': 'plan', 'id': 'pl1'}
TO = {'kind': 'task', 'id': 't1'}


def _mission(state='PLANNING', **rows):
    return {'mission': dict(state=state, **rows)}


def test_planning_blocked_policy_wins_and_questions_join():
    policy = _mission(planning_blocked={'kind': 'policy', 'questions': ['Which repo?']})
    assert P.explain_state(policy) == [
        {'text': 'The policy denies this plan.', 'source': 'mission.planning_blocked'}]
    asks = _mission(planning_blocked={'kind': 'clarify',
                                      'questions': ['Which repo?', 'Which branch?']})
    assert P.explain_state(asks) == [
        {'text': 'Planning asks: Which repo?; Which branch?', 'source': 'mission.planning_blocked'}]
    bare = _mission(planning_blocked={'kind': 'scope', 'questions': []})
    assert P.explain_state(bare) == [
        {'text': 'Planning is blocked (scope).', 'source': 'mission.planning_blocked'}]


def test_route_explanation_replaces_result_and_unblock_time_is_appended():
    x = {'mission': {'state': 'PLANNING'},
         'route': {'result': 'blocked', 'explanation': 'no account has room',
                   'unblock_at': '2026-09-29T12:30:00Z'}}
    assert P.explain_state(x) == [
        {'text': 'Routing: no account has room (retry after 2026-09-29T12:30:00Z)',
         'source': 'route_decision'}]
    bare = {'mission': {'state': 'PLANNING'}, 'route': {'result': 'ask', 'explanation': None}}
    assert P.explain_state(bare) == [{'text': 'Routing: ask', 'source': 'route_decision'}]


def test_execution_prefers_stop_reason_and_lowers_the_state_label():
    label = P.present('execution', 'FAILED')['label'].lower()
    both = {'mission': {'state': 'EXECUTING'},
            'execution': {'state': 'FAILED', 'stop_reason': 'timeout', 'exit_reason': 'crash'}}
    assert P.explain_state(both) == [
        {'text': 'The last execution %s: timeout.' % label, 'source': 'execution'}]
    only_exit = {'mission': {'state': 'EXECUTING'},
                 'execution': {'state': 'FAILED', 'exit_reason': 'crash'}}
    assert P.explain_state(only_exit)[0]['text'] == 'The last execution %s: crash.' % label


def test_verification_names_only_the_checks_that_did_not_pass_or_skip():
    x = {'mission': {'state': 'EXECUTING'}, 'verification': {'state': 'FAILED', 'checks': [
        {'name': 'lint', 'result': 'fail'}, {'name': 'unit', 'result': 'pass'},
        {'name': 'types', 'result': 'skip'}, {'name': 'e2e', 'result': 'error'}]}}
    label = P.present('verification', 'FAILED')['label']
    assert P.explain_state(x) == [
        {'text': 'Verification: %s (lint, e2e).' % label, 'source': 'verification'}]


@pytest.mark.parametrize('state, sentence', [
    ('COMPLETED', 'Completed: its result was verified, and a review accepted it.'),
    ('CANCELLED', 'Cancelled.'),
])
def test_terminal_missions_say_their_fixed_sentence(state, sentence):
    assert P.explain_state({'mission': {'state': state}}) == [
        {'text': sentence, 'source': 'mission.state'}]


def test_no_row_explaining_the_state_says_so():
    assert P.explain_state({'mission': {'state': 'PLANNING'}}) == [
        {'text': 'No recorded reason.', 'source': 'none'}]


@pytest.mark.parametrize('active, needs, sentence', [
    (1, 1, 'Archeus is working on 1 mission. 1 needs you.'),
    (2, 0, 'Archeus is working on 2 missions. Nothing needs you.'),
    (0, 2, 'Archeus is idle. 2 need you.'),
    (0, 0, 'Archeus is idle. Nothing needs you.'),
])
def test_state_sentence_singular_and_plural(active, needs, sentence):
    assert P.state_sentence(active, needs) == sentence


def test_ago_reads_a_utc_offset_as_the_same_instant():
    assert P.ago('2026-09-29T14:00:00+02:00', NOW) == 'just now'
    assert P.ago('2026-09-29T12:30:00+00:00', NOW) == 'in 30 min'
    assert P.ago('2026-09-29T11:00:00.000Z', NOW) == '1 h ago'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: archeus/cli/tui/present.py:255-256 str(rel) shows a '
                          'relations edge with no rel as the word None')
def test_relations_edge_without_rel_is_not_shown_as_None():
    rows = P.edge_rows([{'from': OF, 'to': TO, 'field': 'relations.supersedes'}], OF)
    assert 'None' not in rows[0]['rel']
