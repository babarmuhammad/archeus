"""T-2157 (P20): second round on archeus/core/domain/entities.py.

Round one (test_gaps_core_domain_entities_a/_b, test_gaps27_core_domain_entities_b,
test_domain.py) covers the main validation branches. This file covers what those do
not: wrong-type inputs that escape as TypeError or AttributeError, non-finite and
bool numbers in fields the code never checks, single-line text fields that take
control characters, a list-of-strings check that accepts a bare string, and the
round trips through to_dict / from_dict. In-memory only: no I/O, no clock, no
process, no network.

Status key: OPEN = strict xfail, the source defect is still there; pass = a
passing pin of correct behaviour. No source was edited, so nothing is FIXED here.

Defects (strict xfail):
  OPEN  entities.py:1322        Review: a bare str passes the list-of-strings check
                                (iterates characters) and is stored as a str
  OPEN  entities.py:1382        ArtifactRecord: produced_by that is not a Ref raises
                                AttributeError, not ValueError
  OPEN  entities.py:990, 995    Task: action_classes / capabilities_required that are
                                not iterable raise TypeError from set()
  OPEN  entities.py:679         Intent: target_refs not iterable raises TypeError
  OPEN  entities.py:900         Plan: assumptions not iterable raises TypeError
  OPEN  entities.py:812         Mission: success_criteria not iterable raises TypeError
  OPEN  entities.py:736         Mission.priority: no int check (docs: "integer");
                                'high' and 1.5 accepted
  OPEN  entities.py:259/287/713 Workspace.name, Project.name, Mission.title: ESC, CR and
                                LF accepted in single-line text fields
  OPEN  entities.py:1334        Feedback.subject: no check, a str is accepted for a Ref
  OPEN  entities.py:1232        Verification.independent: no bool check, 'no' accepted
  OPEN  entities.py:1068        Execution.pressure: no finite check, NaN and True accepted
                                (domain-model: a ratio)
  OPEN  entities.py:1034        Execution.pid: no int check, True accepted
  OPEN  entities.py:1196        Checkpoint.plan_version: no int check, True accepted
  OPEN  entities.py:620         Message.text: no str check, 5 accepted

Passing pins (correct edges, no mark):
  pass  entities.py:96-100      Action dict with a missing or extra key -> ValueError
                                (the f.type(**v) branch; one pin, the open question)
  pass  entities.py:157-163     from_dict refuses unknown and missing fields
  pass  entities.py:152-164,94  to_dict -> JSON -> from_dict keeps the value (Mission,
                                Feedback with a Ref, Verification with a Ref and a
                                check list, PolicyDecision with an Action, Review)
  pass  entities.py:109-110,1448,1463  id None, a list or a blank id -> ValueError
  pass  entities.py:1171-1176   Session: headless needs execution_id; no over-launch
  pass  entities.py:1132        Session: a bool cursor is refused (_NONNEG)
  pass  entities.py:586-588     Conversation: mission kind and mission_id go together
  pass  entities.py:1546-1550,1531  ResourcePolicy: reserves within allocation; int only
  pass  entities.py:1551-1555   ResourcePolicy budgets: no NaN, no bool, known keys only
  pass  entities.py:998-999,947 Task estimate is an int 1-5, bool refused
  pass  entities.py:993-994     Task cannot depend on itself
  pass  entities.py:1811-1819   PolicyRule: DENY locked; GLOBAL has no scope and no user source
  pass  entities.py:507-516     check_glob refuses absolute, drive, backslash, '..' and
                                control characters; accepts 'a..b'
  pass  entities.py:519-543     check_constraint: exact spec keys, typed, layers >= 2
  pass  entities.py:1650-1654   UsageSnapshot: utilisation finite and >= 0
  pass  entities.py:1689-1700   UsageLedger: a route decision, figures int, cost finite
  pass  entities.py:680-684     Intent.confidence: finite in 0..1, bool refused
  pass  entities.py:1263-1273   Verification: task or mission subject, criterion rule
  pass  entities.py:840-843     PauseBatch: names at least one mission
  pass  entities.py:397-402     Meeting.held_at: None allowed, blank refused
  pass  entities.py:379         Idea.text: blank refused
  pass  entities.py:130-138,1418-1420  Identity, Person, ContextPackage: id of the right kind

Owner questions (no test written, see report): an Execution whose ended_at precedes
started_at is accepted (entities.py:1062-1063, no rule in domain-model.md); a Mission
title or objective has no length cap (domain-model.md sets 2 KB for a knowledge body
only); timestamps are free strings, never format-checked.
"""

import json

import pytest

from archeus.core.domain import entities as E, ids
from archeus.core.domain.actions import Action
from archeus.core.domain.values import Ref


def _i(kind):
    return ids.new_id(kind)


def _mission(**kw):
    kw.setdefault('title', 't')
    kw.setdefault('objective', 'o')
    return E.Mission(id=_i('mission'), workspace_id=ids.GLOBAL_WORKSPACE, **kw)


def _task(**kw):
    kw.setdefault('key', 'k')
    kw.setdefault('title', 't')
    kw.setdefault('kind', 'code_change')
    return E.Task(id=_i('task'), plan_id=_i('plan'), mission_id=_i('mission'), **kw)


def _execution(**kw):
    return E.Execution(id=_i('execution'), task_id=_i('task'), mission_id=_i('mission'), **kw)


def _review(**kw):
    return E.Review(id=_i('review'), mission_id=_i('mission'), reviewer='r', **kw)


def _artifact_record(**kw):
    kw.setdefault('artifact_id', 'a' * 64)
    kw.setdefault('produced_by', Ref('execution', _i('execution')))
    kw.setdefault('kind', 'report')
    return E.ArtifactRecord(id=_i('artifact_record'), **kw)


def _intent(**kw):
    return E.Intent(id=_i('intent'), message_id=_i('message'), utterance='u', kind='question',
                    **kw)


def _plan(**kw):
    return E.Plan(id=_i('plan'), mission_id=_i('mission'), **kw)


def _verification(**kw):
    kw.setdefault('subject', Ref('task', _i('task')))
    kw.setdefault('verifier', 'code')
    return E.Verification(id=_i('verification'), **kw)


def _wire(obj):
    """to_dict through JSON and back: what a stored row or a wire payload does."""
    return type(obj).from_dict(json.loads(json.dumps(obj.to_dict())))


# ── defects: strict xfail ───────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason='entities.py:1322 — defect: a bare str passes the '
                   'list-of-strings check (it iterates characters) and is stored as a str')
def test_a_review_list_given_as_a_bare_string_is_refused_as_a_value_error():
    with pytest.raises(ValueError):
        _review(risks='abc')


@pytest.mark.xfail(strict=True, reason='entities.py:1382 — defect: produced_by that is not a '
                   'Ref raises AttributeError, not a ValueError')
def test_an_artifact_record_produced_by_a_string_is_refused_as_a_value_error():
    with pytest.raises(ValueError):
        _artifact_record(produced_by='execution')


@pytest.mark.xfail(strict=True, reason='entities.py:990 and 995 — defect: a non-iterable '
                   'action_classes or capabilities_required raises TypeError from set()')
@pytest.mark.parametrize('field', ['action_classes', 'capabilities_required'])
def test_a_task_list_field_that_is_not_a_list_is_refused_as_a_value_error(field):
    with pytest.raises(ValueError):
        _task(**{field: 5})


@pytest.mark.xfail(strict=True, reason='entities.py:679 — defect: target_refs that is not '
                   'iterable raises TypeError, not a ValueError')
def test_an_intent_target_refs_that_is_not_a_list_is_refused_as_a_value_error():
    with pytest.raises(ValueError):
        _intent(target_refs=5)


@pytest.mark.xfail(strict=True, reason='entities.py:900 — defect: assumptions that is not '
                   'iterable raises TypeError, not a ValueError')
def test_a_plan_assumptions_that_is_not_a_list_is_refused_as_a_value_error():
    with pytest.raises(ValueError):
        _plan(assumptions=5)


@pytest.mark.xfail(strict=True, reason='entities.py:812 — defect: success_criteria that is not '
                   'iterable raises TypeError, not a ValueError')
def test_a_mission_success_criteria_that_is_not_a_list_is_refused_as_a_value_error():
    with pytest.raises(ValueError):
        _mission(success_criteria=5)


@pytest.mark.xfail(strict=True, reason='entities.py:736 — defect: Mission.priority has no int '
                   'check (docs: "integer"); a str or a float is accepted')
@pytest.mark.parametrize('bad', ['high', 1.5], ids=['str', 'float'])
def test_a_mission_priority_is_an_integer(bad):
    with pytest.raises(ValueError):
        _mission(priority=bad)


@pytest.mark.xfail(strict=True, reason='entities.py:259, 287, 713 — defect: single-line '
                   'name and title fields accept ESC, CR and LF')
@pytest.mark.parametrize('build', [
    lambda: E.Workspace(id=_i('workspace'), name='x\x1b[2Jy'),
    lambda: E.Project(id=_i('project'), workspace_id=ids.GLOBAL_WORKSPACE, name='a\rb'),
    lambda: _mission(title='a\nb'),
], ids=['workspace-name-esc', 'project-name-cr', 'mission-title-lf'])
def test_a_single_line_name_or_title_refuses_control_characters(build):
    with pytest.raises(ValueError):
        build()


@pytest.mark.xfail(strict=True, reason='entities.py:1334 — defect: Feedback.subject has no '
                   'check, so a bare str is accepted where a Ref belongs')
def test_feedback_subject_must_be_a_reference():
    with pytest.raises(ValueError):
        E.Feedback(id=_i('feedback'), subject='x', signal='positive')


@pytest.mark.xfail(strict=True, reason='entities.py:1232 — defect: Verification.independent has '
                   'no bool check; the string "no" is accepted')
def test_a_verification_independent_flag_is_a_bool():
    with pytest.raises(ValueError):
        _verification(independent='no')


@pytest.mark.xfail(strict=True, reason='entities.py:1068 — defect: Execution.pressure has no '
                   'finite check; NaN and True are accepted (a ratio per domain-model)')
@pytest.mark.parametrize('bad', [float('nan'), True], ids=['nan', 'bool'])
def test_an_execution_pressure_is_a_finite_number(bad):
    with pytest.raises(ValueError):
        _execution(pressure=bad)


@pytest.mark.xfail(strict=True, reason='entities.py:1034 — defect: Execution.pid has no int '
                   'check; True is accepted as a process id')
def test_an_execution_pid_is_a_plain_int():
    with pytest.raises(ValueError):
        _execution(pid=True)


@pytest.mark.xfail(strict=True, reason='entities.py:1196 — defect: Checkpoint.plan_version has '
                   'no int check; True is accepted')
def test_a_checkpoint_plan_version_is_an_int():
    with pytest.raises(ValueError):
        E.Checkpoint(id=_i('checkpoint'), execution_id=_i('execution'), mission_id=_i('mission'),
                     trigger='user', plan_version=True)


@pytest.mark.xfail(strict=True, reason='entities.py:620 — defect: Message.text has no str check; '
                   'an int is accepted')
def test_a_message_text_is_a_string():
    with pytest.raises(ValueError):
        E.Message(id=_i('message'), conversation_id=_i('conversation'), author='user', text=5)


# ── passing pins: correct edges ─────────────────────────────────────────────

def test_a_nested_action_dict_with_a_missing_or_extra_key_is_a_value_error():
    """entities.py:96-100: the f.type(**v) branch turns the TypeError into a ValueError.
    One pin only: the other dict-typed fields are not coerced, see the report."""
    for bad in ({'target': 'x'}, {'action_class': 'write_repo', 'target': 'x', 'zzz': 1}):
        with pytest.raises(ValueError, match='not an Action'):
            E.PolicyDecision(id=_i('policy_decision'), decision='ALLOW', action=bad)


def test_from_dict_refuses_unknown_and_missing_fields():
    """entities.py:157-163."""
    with pytest.raises(ValueError, match='unknown fields'):
        E.Workspace.from_dict({'id': _i('workspace'), 'name': 'w', 'extra': 1})
    with pytest.raises(ValueError, match='missing fields'):
        E.Workspace.from_dict({'id': _i('workspace')})


def test_rows_round_trip_through_json_without_changing_a_value():
    """entities.py:152-164 and 94-95: lists become tuples, Ref and Action dicts come back as
    their classes, and nothing else moves."""
    rows = [
        _mission(requirements=({'text': 'r', 'origin': 'explicit'},),
                 success_criteria=({'text': 'c', 'check': 'human'},),
                 resource_preferences={'preferred_accounts': ['acc_x'], 'max_cost_band': 'low'}),
        E.Feedback(id=_i('feedback'), subject=Ref('task', _i('task')), signal='positive'),
        _verification(checks=({'name': 'n', 'kind': 'command', 'result': 'pass',
                               'argv': ['a']},)),
        E.PolicyDecision(id=_i('policy_decision'), decision='ALLOW',
                         action=Action(action_class='write_repo', target='x', argv=('a', 'b'))),
        _review(risks=('x',)),
    ]
    for row in rows:
        assert _wire(row) == row


@pytest.mark.parametrize('bad', ['', '   ', None, ['claude_code'], 'Claude Code'],
                         ids=['empty', 'blank', 'none', 'list', 'spaced'])
def test_a_harness_or_provider_terms_id_is_a_blank_refused_harness_id(bad):
    """entities.py:109-110 (base id check), 1448 and 1463 (harness id pattern)."""
    with pytest.raises(ValueError):
        E.Harness(id=bad)
    with pytest.raises(ValueError):
        E.ProviderTerms(id=bad)


def test_a_headless_session_names_its_execution_and_cannot_over_launch():
    """entities.py:1171-1176."""
    base = dict(id=_i('session'), harness_id='claude_code', workspace_id=ids.GLOBAL_WORKSPACE,
                cwd='c')
    with pytest.raises(ValueError, match='names the execution'):
        E.Session(mode='headless', execution_id=None, **base)
    with pytest.raises(ValueError, match='launched more'):
        E.Session(mode='interactive_attached', launch_seq=1, launched_seq=2, **base)


def test_a_session_cursor_refuses_a_bool():
    """entities.py:1132 (_NONNEG excludes bool)."""
    with pytest.raises(ValueError):
        E.Session(id=_i('session'), harness_id='claude_code', workspace_id=ids.GLOBAL_WORKSPACE,
                  cwd='c', mode='manual', last_seen_seq=True)


def test_a_mission_conversation_names_its_mission_and_the_primary_one_does_not():
    """entities.py:586-588."""
    with pytest.raises(ValueError, match='mission thread'):
        E.Conversation(id=_i('conversation'), kind='mission')
    with pytest.raises(ValueError, match='mission thread'):
        E.Conversation(id=_i('conversation'), kind='primary', mission_id=_i('mission'))


def test_a_resource_policy_reserves_fit_its_allocation_and_are_ints():
    """entities.py:1531, 1546-1550."""
    base = dict(id=_i('resource_policy'), account_id=_i('account'))
    with pytest.raises(ValueError, match='reserves exceed'):
        E.ResourcePolicy(allocation_pct=50, reserve_pct=40, brain_reserve_pct=20, **base)
    with pytest.raises(ValueError, match='integer'):
        E.ResourcePolicy(allocation_pct=100.0, **base)
    with pytest.raises(ValueError, match='<= 100'):
        E.ResourcePolicy(allocation_pct=101, **base)


def test_resource_policy_budgets_refuse_nan_bool_and_unknown_keys():
    """entities.py:1551-1555."""
    base = dict(id=_i('resource_policy'), account_id=_i('account'))
    for budgets in ({'cost_per_day': float('nan')}, {'tokens_per_day': True},
                    {'tokens_per_week': 5}):
        with pytest.raises(ValueError, match='budget'):
            E.ResourcePolicy(budgets=budgets, **base)


@pytest.mark.parametrize('estimate', [0, 6, True], ids=['zero', 'six', 'bool'])
def test_a_task_estimate_is_an_int_from_one_to_five(estimate):
    """entities.py:998-999 and 947 (_MIN1 refuses bool before the range check)."""
    with pytest.raises(ValueError):
        _task(estimate=estimate)


def test_a_task_cannot_depend_on_itself():
    """entities.py:993-994."""
    with pytest.raises(ValueError, match='depend on itself'):
        _task(key='k', depends_on=('k',))


def test_a_denied_rule_is_locked_and_a_global_rule_is_core_own():
    """entities.py:1814-1819."""
    with pytest.raises(ValueError, match='always locked'):
        E.PolicyRule(id=_i('policy_rule'), scope_level='USER', scope_ref='u1',
                     action_class='write_repo', decision='DENY', locked=False)
    with pytest.raises(ValueError, match="Core's own"):
        E.PolicyRule(id=_i('policy_rule'), scope_level='GLOBAL', scope_ref=None,
                     action_class='write_repo', decision='ALLOW', source='user')


@pytest.mark.parametrize('bad', ['/abs', 'C:x', 'a\\b', 'a/../b', 'a\nb', '', '   '],
                         ids=['absolute', 'drive', 'backslash', 'dotdot', 'newline', 'empty',
                              'blank'])
def test_check_glob_refuses_paths_that_leave_the_repository(bad):
    """entities.py:507-516."""
    with pytest.raises(ValueError):
        E.check_glob(bad)


def test_check_glob_accepts_a_dotdot_inside_a_segment():
    """entities.py:514: '..' is refused as a segment only."""
    E.check_glob('src/a..b/*.py')


@pytest.mark.parametrize('bad', [
    {'kind': 'forbid_dependency', 'spec': {'from': 'a', 'to': 'b', 'extra': 1}},
    {'kind': 'module_exists', 'spec': {'path': True}},
    {'kind': 'require_layering', 'spec': {'layers': ['only_one']}},
    {'kind': 'framework_pinned', 'spec': {'package': '  ', 'version': None}},
    {'kind': 'nope', 'spec': {}},
], ids=['extra-key', 'bool-str', 'one-layer', 'blank-package', 'unknown-kind'])
def test_a_constraint_is_exactly_its_known_spec(bad):
    """entities.py:519-543."""
    with pytest.raises(ValueError):
        E.check_constraint(bad)


def test_non_finite_and_bool_numbers_are_refused_in_usage_and_intent():
    """entities.py:1650-1654, 1698-1700, 680-684."""
    with pytest.raises(ValueError, match='utilisation_pct'):
        E.UsageSnapshot(id=_i('usage_snapshot'), account_id=_i('account'), window='5h',
                        utilisation_pct=float('nan'), source='usage_api',
                        observed_at='2026-11-15T00:00:00Z')
    with pytest.raises(ValueError, match='cost_usd'):
        E.UsageLedger(id=_i('usage_ledger'), route_decision_id=_i('route_decision'),
                      cost_usd=float('inf'))
    with pytest.raises(ValueError, match='confidence'):
        _intent(confidence=float('nan'))
    with pytest.raises(ValueError, match='confidence'):
        _intent(confidence=True)


def test_a_verification_is_of_a_task_or_mission_with_a_criterion_rule():
    """entities.py:1263-1270."""
    with pytest.raises(ValueError, match='task or a mission'):
        _verification(subject=Ref('plan', _i('plan')))
    with pytest.raises(ValueError, match='names its criterion'):
        _verification(subject=Ref('mission', _i('mission')))
    with pytest.raises(ValueError, match='names its criterion'):
        _verification(subject=Ref('task', _i('task')), criterion=0)


def test_a_pause_batch_names_at_least_one_mission():
    """entities.py:840-843."""
    with pytest.raises(ValueError, match='pause batch'):
        E.PauseBatch(id=_i('pause_batch'), mission_ids=())


def test_meeting_held_at_may_be_none_but_not_blank_and_an_idea_needs_text():
    """entities.py:397-402 (held_at optional, _TEXT otherwise) and 379."""
    E.Meeting(id=_i('meeting'), workspace_id=ids.GLOBAL_WORKSPACE, name='m', held_at=None)
    with pytest.raises(ValueError, match='held_at'):
        E.Meeting(id=_i('meeting'), workspace_id=ids.GLOBAL_WORKSPACE, name='m', held_at='  ')
    with pytest.raises(ValueError, match='text'):
        E.Idea(id=_i('idea'), workspace_id=ids.GLOBAL_WORKSPACE, text='  ')


def test_a_mission_title_must_be_non_blank():
    """entities.py:713 with the base _TEXT check."""
    with pytest.raises(ValueError, match='title'):
        _mission(title='   ')


def test_reference_fields_refuse_a_value_that_is_not_an_id_of_their_kind():
    """entities.py:130-138 (auto workspace/project/organization refs), 1418-1420."""
    with pytest.raises(ValueError, match='not a user id'):
        E.Identity(id=_i('identity'), user_id=5)
    with pytest.raises(ValueError, match='not a organization id'):
        E.Person(id=_i('person'), workspace_id=ids.GLOBAL_WORKSPACE, name='p',
                 organization_id=['x'])
    with pytest.raises(ValueError, match='not a project id'):
        E.ContextPackage(id=_i('context_package'), workspace_id=ids.GLOBAL_WORKSPACE,
                         subject_kind='project', subject_id=_i('mission'))


def test_a_usage_ledger_row_belongs_to_its_route_decision():
    """entities.py:1689-1692."""
    with pytest.raises(ValueError, match='route decision'):
        E.UsageLedger(id=_i('usage_ledger'))
