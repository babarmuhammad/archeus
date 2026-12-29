"""R52 probes for archeus/core/policy (engine.py, rules.py) and archeus/core/verification
(evidence.py) plus the pure verdict and criteria functions of archeus/core/application/
verification.py: rule expiry at the clock, precedence of specific and locked rules,
DENY against ALLOW at one level, boundary violations and their `outside` answer, the
task contract, the emergency stop, unclassified actions, a missing class, a traversal
segment with a trailing space, verdict aggregation over checks, check results from
exit codes, criteria readings, uncovered criteria, and the weakening findings of a diff.
Pure calls only.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import verification as app_verification
from archeus.core.domain.actions import Action
from archeus.core.policy import engine
from archeus.core.policy import rules as R
from archeus.core.verification import evidence

NOW = '2026-06-01T00:00:00.000Z'
PAST = '2026-05-01T00:00:00.000Z'


def _ctx(rules=(), **over):
    ctx = {'stage': 'plan', 'chain': {'USER': 'usr_1', 'PROJECT': 'prj_1', 'MISSION': 'msn_1'},
           'profiles': {'USER': None}, 'rules': list(rules), 'now': NOW, 'estop': False}
    ctx.update(over)
    return ctx


def _rule(**over):
    base = dict(id='u1', scope_level='PROJECT', scope_ref='prj_1', action_class='write_repo',
                decision='ALLOW', source='user')
    base.update(over)
    return R.rule(**base)


def _act(action_class='write_repo', **over):
    return Action(action_class=action_class, target='t', **over)


def test_an_expired_allow_does_not_allow_and_an_unexpired_one_does():
    expired = _rule(expires_at=PAST)
    assert engine.evaluate_item(_act(paths=('src/a.py',)), _ctx([expired]))['decision'] == 'ASK'
    live = _rule(expires_at='2026-12-01T00:00:00.000Z')
    assert engine.evaluate_item(_act(paths=('src/a.py',)), _ctx([live]))['decision'] == 'ALLOW'


def test_a_rule_expiring_at_exactly_the_clock_is_already_expired():
    r = _rule(expires_at=NOW)
    assert engine.evaluate_item(_act(paths=('src/a.py',)), _ctx([r]))['decision'] == 'ASK'


def test_a_project_allow_beats_the_global_ask_for_its_class():
    out = engine.evaluate_item(_act(paths=('src/a.py',)), _ctx([_rule()]))
    assert (out['decision'], out['deciding_rule']) == ('ALLOW', 'u1')


def test_a_deny_at_the_same_level_beats_an_allow_and_is_recorded_as_a_conflict():
    rules = [_rule(id='u_allow'), _rule(id='u_deny', decision='DENY')]
    out = engine.evaluate_item(_act(paths=('src/a.py',)), _ctx(rules))
    assert out['decision'] == 'DENY'
    assert sorted(out['conflicts']) == ['u_allow', 'u_deny']


def test_a_locked_global_ask_still_binds_under_a_project_allow_for_prod_deploys():
    out = engine.evaluate_item(_act('deploy', environment='prod'),
                               _ctx([_rule(action_class='deploy')]))
    assert out['decision'] == 'ASK'
    assert out['step_up'] is True


def test_a_violated_boundary_answers_its_outside_and_an_inside_path_is_within_it():
    awb = _rule(decision='ALLOW_WITHIN_BOUNDARY', boundary={'paths': ['@workspace/**']})
    assert engine.evaluate_item(_act(paths=('src/a.py',)), _ctx([awb]))['decision'] == \
        'ALLOW_WITHIN_BOUNDARY'
    assert engine.evaluate_item(_act(paths=('/etc/hosts',)), _ctx([awb]))['decision'] == 'ASK'
    denied = _rule(decision='ALLOW_WITHIN_BOUNDARY', boundary={'paths': ['@workspace/**']},
                   outside='DENY')
    assert engine.evaluate_item(_act(paths=('/etc/hosts',)), _ctx([denied]))['decision'] == 'DENY'


def test_a_stored_outside_of_allow_is_never_the_answer_to_a_violation():
    awb = _rule(decision='ALLOW_WITHIN_BOUNDARY', boundary={'paths': ['@workspace/**']},
                outside='ALLOW')
    out = engine.evaluate_item(_act(paths=('/etc/hosts',)), _ctx([awb]))
    assert out['decision'] == 'ASK'


def test_a_restrictive_rule_matches_an_action_that_names_no_environment():
    out = engine.evaluate_item(_act('destructive'), _ctx())
    assert out['decision'] == 'DENY'


def test_a_class_the_dispatched_task_did_not_declare_asks_under_the_task_contract():
    out = engine.evaluate_item(_act(paths=('src/a.py',)),
                               _ctx(stage='dispatch', task_classes=['read']))
    assert (out['decision'], out['deciding_rule']) == ('ASK', 'builtin:task-contract')


def test_an_emergency_stop_denies_even_a_read():
    out = engine.evaluate_item(_act('read'), _ctx(estop=True))
    assert out['decision'] == 'DENY' and out['deciding_rule'] == 'builtin:estop'


def test_an_unclassified_action_takes_the_strictest_of_its_classes():
    out = engine.evaluate_item(_act('read'), _ctx(unclassified=True, task_classes=['read']))
    assert out['decision'] == 'ASK'
    assert out['reason'].startswith('unclassified action, judged as its strictest class')


def test_an_action_class_outside_the_table_is_refused_before_any_rule_is_read():
    with pytest.raises(ValueError):
        engine.evaluate_item(Action(action_class='no_such_class', target='t'), _ctx())


def _platform(monkeypatch, name):
    # the module reads os.name for the platform, so both branches run on every system
    monkeypatch.setattr(R, 'os', SimpleNamespace(name=name))


@pytest.fixture
def windows(monkeypatch):
    _platform(monkeypatch, 'nt')


def test_a_parent_step_is_not_inside_the_base():
    assert R.inside('a/../secret', 'a/**') is False
    assert R.inside('a/..', '@workspace/**') is False


@pytest.mark.parametrize('segment', ['.. ', '..  ', '.. .'])
def test_a_parent_step_in_any_windows_spelling_is_not_inside_the_base(windows, segment):
    assert R.inside('a/%s/secret' % segment, 'a/**') is False
    assert R.inside('a/%s' % segment, '@workspace/**') is False


@pytest.mark.parametrize('segment', ['.. ', '..  ', '.. .'])
def test_on_posix_dots_with_spaces_are_an_ordinary_name(monkeypatch, segment):
    _platform(monkeypatch, 'posix')
    assert R.inside('a/%s/secret' % segment, 'a/**') is True


def test_a_single_dot_segment_stays_inside_its_base():
    assert R.inside('a/./secret', 'a/**') is True


@pytest.mark.parametrize('checks,want', [
    ([{'kind': 'command', 'result': 'pass'}, {'kind': 'command', 'result': 'fail'}], 'FAILED'),
    ([{'kind': 'command', 'result': 'pass'}, {'kind': 'command', 'result': 'error'}], 'ERROR'),
    ([{'kind': 'command', 'result': 'error'}, {'kind': 'command', 'result': 'fail'}], 'FAILED'),
    ([{'kind': 'git', 'result': 'pass'}], 'ERROR'),
    ([], 'ERROR'),
    ([{'kind': 'command', 'result': 'pass'}, {'kind': 'git', 'result': 'pass'}], 'PASSED'),
])
def test_a_verdict_is_failed_over_errored_over_passed_and_needs_a_command(checks, want):
    assert app_verification.verdict_of(checks) == want


def test_a_check_with_an_error_is_an_error_and_a_timeout_without_an_exit_code_fails():
    base = {'output': None, 'duration_ms': 1, 'output_bytes': 0, 'truncated': False}
    errored = evidence.check_of('test', 'pytest -q', ['pytest', '-q'],
                                dict(base, exit_code=0, error='boom'))
    timed_out = evidence.check_of('test', 'pytest -q', ['pytest', '-q'],
                                  dict(base, exit_code=None, error=None))
    assert (errored['result'], timed_out['result'], timed_out['detail']) == \
        ('error', 'fail', 'exit None')


def test_a_readings_follow_the_verdict_for_automatic_criteria_and_keep_manual_ones():
    criteria = [{'check': 'automatic', 'result': 'unknown', 'text': 'a'},
                {'check': 'manual', 'result': 'satisfied', 'text': 'b'}]
    got = app_verification.readings(criteria, 'ERROR')
    assert [c['result'] for c in got] == ['unknown', 'satisfied']
    assert app_verification.readings(criteria, 'FAILED')[0]['result'] == 'failed'


def test_a_criterion_no_passed_verification_satisfied_is_uncovered():
    task = SimpleNamespace(acceptance=('first', 'second'))
    vs = [SimpleNamespace(state='PASSED',
                          criteria=[{'index': 0, 'result': 'satisfied'},
                                    {'index': 1, 'result': 'unknown'}]),
          SimpleNamespace(state='FAILED',
                          criteria=[{'index': 1, 'result': 'satisfied'}])]
    assert app_verification.uncovered(task, vs) == [1]


def test_a_deleted_test_file_and_an_added_skip_marker_are_both_findings():
    diff = '\n'.join([
        'diff --git a/tests/test_a.py b/tests/test_a.py',
        'deleted file mode 100644',
        '--- a/tests/test_a.py',
        '+++ /dev/null',
        '@@ -1,2 +0,0 @@',
        '-def test_one():',
        '-    assert 1 == 1',
        'diff --git a/tests/test_b.py b/tests/test_b.py',
        '--- a/tests/test_b.py',
        '+++ b/tests/test_b.py',
        '@@ -1 +1,2 @@',
        '-def test_two():',
        '+@pytest.mark.skip',
        '+def test_two():',
        ''])
    found = evidence.weakening(diff)
    assert 'test file deleted: tests/test_a.py' in found
    assert any(f.startswith('skip/xfail/only marker added: tests/test_b.py') for f in found)
