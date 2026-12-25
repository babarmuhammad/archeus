"""Q510: a listed verb written after an option is judged as the verb too. The
commands below are only judged as text; nothing runs."""
import time

import pytest

from archeus.core.domain.actions import ACTION_CLASSES, BINDING_KEYS, action_hash, item
from archeus.core.execution import canonical as C
from archeus.core.policy import engine as E
from archeus.core.policy import rules as R

#: a task with ordinary classes, at the action stage
TASK = ['exec', 'write_repo', 'read', 'git_commit']


def _actions(command):
    (actions, unclassified), _ = C.canonicalise_hook('Bash', command, {'workdir': '.'})
    return actions, unclassified


def _decide(command, ctx, canon=None):
    """The strictest answer over the call's actions: (strictness, step-up)."""
    actions, unclassified = canon or _actions(command)
    got = [E.evaluate_item(a, dict(ctx, unclassified=unclassified)) for a in actions]
    return max((R.STRICTNESS[r['decision']], r['step_up']) for r in got)


def _before(command, ctx):
    """An option-led command was held whole before Q510."""
    return _decide(command, ctx, ([C._unclassified('command', (command, 'Bash'))], True))


def _ctx(profile, rules=(), classes=TASK):
    return {'stage': 'action', 'chain': {'USER': 'u'}, 'profiles': {'USER': profile},
            'rules': list(rules), 'task_classes': classes}


def _rule(decision, cls):
    return R.rule(id='mine-%s-%s' % (decision, cls), scope_level='GLOBAL', action_class=cls,
                  decision=decision)


def _deny(cls):
    return _rule('DENY', cls)


#: (with an option first, the plain form, the classes its labels carry)
PAIRS = (
    ('terraform -chdir=infra destroy', 'terraform destroy', {'destructive'}),
    ('terraform -chdir=infra apply', 'terraform apply', {'deploy'}),
    ('helm --namespace x uninstall y', 'helm uninstall y', {'destructive'}),
    ('kubectl -l a=b delete pods --all', 'kubectl delete pods --all', {'destructive'}),
    ('kubectl -n x apply -f y', 'kubectl apply -f y', {'deploy'}),
    ('docker --context x rm y', 'docker rm y', {'destructive'}),
    ('docker -H x push y', 'docker push y', {'deploy'}),
    ('npm --prefix app publish', 'npm publish', {'deploy'}),
    ('npm --prefix a install', 'npm install', {'install'}),
    ('pip -q install y', 'pip install y', {'install'}),
    ('gh -R o/r release create v1', 'gh release create v1', {'deploy'}),
    ('git -C x add f', 'git add f', {'write_repo'}),
    ('git -C x commit -m y', 'git commit -m y', {'git_commit'}),
    ('git --no-pager push origin main', 'git push origin main', {'git_push'}),
    ('git -C x push origin +main', 'git push origin +main', {'git_push', 'destructive'}),
    ('git -C x push origin :main', 'git push origin :main', {'git_push', 'destructive'}),
    ('git -C x reset HEAD', 'git reset HEAD', {'destructive'}),
    ('git -C x clean -n', 'git clean -n', {'destructive'}),
    ('git -C x fetch', 'git fetch', {'web'}),
    # a value that spells a verb is judged as the verb (the accepted rare refusal)
    ('kubectl -n delete get pods', 'kubectl delete', {'destructive'}),
    ('terraform -chdir=x apply destroy', 'terraform destroy', {'deploy', 'destructive'}),
)


@pytest.mark.parametrize('command, plain, classes', PAIRS)
def test_the_verb_behind_an_option_is_labelled_and_the_call_stays_held(command, plain, classes):
    actions, unclassified = _actions(command)
    assert unclassified
    assert {a.action_class for a in actions} == classes
    assert all(a.argv == (command, 'Bash') and a.paths is None for a in actions)


@pytest.mark.parametrize('command', (
    'terraform -chdir=infra plan', 'git -C x status', 'docker --context x ps',
    'terraform -chdir=infra destroyer', 'unknown -x destroy', 'terraform -chdir=x destroy; pwd',
    'env terraform -chdir=x destroy',
))
def test_no_listed_verb_leaves_the_call_as_it_was(command):
    actions, unclassified = _actions(command)
    assert unclassified
    assert [(a.action_class, a.target) for a in actions] == [('exec', 'command')]


@pytest.mark.parametrize('profile', sorted(R.PROFILES))
@pytest.mark.parametrize('rules', (
    (), (_deny('destructive'), _deny('deploy')), (_deny('write_repo'),), (_deny('exec'),),
    (_deny('install'),),
    tuple(_rule('ALLOW', c) for c in ACTION_CLASSES),
    tuple(_rule('ASK', c) for c in ('destructive', 'deploy', 'git_push')),
), ids=('profile', 'no-destroy-deploy', 'no-write', 'no-exec', 'no-install', 'allow-all',
        'ask-risky'))
@pytest.mark.parametrize('classes', (TASK, TASK + ['destructive', 'deploy']),
                         ids=('ordinary', 'declared'))
@pytest.mark.parametrize('command, plain, _labels', PAIRS)
def test_no_command_gets_a_weaker_answer(command, plain, _labels, classes, rules, profile):
    ctx = _ctx(profile, rules, classes)
    after = _decide(command, ctx)
    assert after >= _before(command, ctx)
    assert after[0] >= _decide(plain, ctx)[0]          # never behind the plain form


@pytest.mark.parametrize('profile', sorted(R.PROFILES))
@pytest.mark.parametrize('command', (
    'terraform -chdir=infra destroy', 'helm --namespace x uninstall y',
    'kubectl -l a=b delete pods --all', 'docker --context x rm y',
))
def test_what_the_plain_form_is_refused_is_refused(profile, command):
    deny = R.STRICTNESS['DENY']
    assert _before(command, _ctx(profile))[0] < deny
    assert _decide(command, _ctx(profile))[0] == deny


@pytest.mark.parametrize('profile', sorted(R.PROFILES))
@pytest.mark.parametrize('command', ('terraform -chdir=x apply', 'npm --prefix app publish'))
def test_the_persons_own_never_holds_behind_an_option(profile, command):
    ctx = _ctx(profile, [_deny('deploy')])
    assert _before(command, ctx)[0] < R.STRICTNESS['DENY']
    assert _decide(command, ctx)[0] == R.STRICTNESS['DENY']


@pytest.mark.parametrize('command', [c for c, _p, _l in PAIRS])
def test_an_approval_of_the_unlabelled_call_matches_no_labelled_one(command):
    """An approval, and a remembered yes, are of the exact action: class and target are
    part of it, so one given before the label is asked again, never stretched."""
    bind = dict(dict.fromkeys(BINDING_KEYS, 'x'))
    old = C._unclassified('command', (command, 'Bash'))
    for action in _actions(command)[0]:
        assert action.canonical_dict() != old.canonical_dict()
        assert action_hash('action', bind, [item('t', action)]) != action_hash(
            'action', bind, [item('t', old)])


@pytest.mark.parametrize('command', [c for c, _p, _l in PAIRS])
def test_the_emergency_stop_and_a_replay_see_the_same(command):
    ctx = dict(_ctx('standard'), unclassified=True)
    for action in _actions(command)[0]:
        live = E.evaluate_item(action, ctx)
        assert E.evaluate_item(action, dict(ctx, estop=True))['decision'] == 'DENY'
        whole = E.evaluate_item(action, dict(ctx, candidates=E.candidate_rules(ctx)))
        assert {k: whole[k] for k in ('decision', 'class', 'step_up', 'deciding_rule')} == {
            k: live[k] for k in ('decision', 'class', 'step_up', 'deciding_rule')}
        # from the record's own rules alone (one class's), never weaker
        again = E.evaluate_item(action, dict(ctx, candidates=live['matched']))
        assert R.STRICTNESS[again['decision']] >= R.STRICTNESS[live['decision']]


@pytest.mark.parametrize('command', ('git -C x ' + 'push ' * 20000,
                                     'git push -' + 'f' * 100000 + '1'),
                         ids=('many-pushes', 'long-option'))
def test_a_long_command_is_judged_at_once(command):
    began = time.perf_counter()
    assert _actions(command)[0][0].action_class == 'git_push'
    assert time.perf_counter() - began < 2


@pytest.mark.parametrize('command', ('git -C x push origin main push --force',
                                     'git -C x push origin a :b', 'git -C push push origin :b'))
def test_a_forced_or_deleting_push_is_seen_wherever_it_stands(command):
    assert [a.action_class for a in _actions(command)[0]] == ['git_push', 'destructive']
