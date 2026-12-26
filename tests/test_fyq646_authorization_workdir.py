"""PROPOSED-103-3 (verdict DROPPED): the action stage does not lose the workdir.

Qwen said the action-stage policy context carries no workdir, so path rules
evaluate without it. The workdir is not read by the policy engine at all: the
hook path (manager.py) passes it to the canonicaliser, which turns every path
into a workdir-relative one before the rules see it. These tests pin that route:
a relative path_glob DENY must fire for an absolute path inside the workdir.
"""
import os

from archeus.core.execution import canonical as C
from archeus.core.policy import engine as E
from archeus.core.policy import rules as R


def _deny_secret_writes():
    return R.rule(id='user:deny-secret', scope_level='USER', scope_ref='usr_0001',
                  action_class='write_repo', decision='DENY', match={'path_glob': 'secret/**'})


def _ctx():
    return {'stage': 'action', 'chain': {'USER': 'usr_0001'}, 'profiles': {'USER': 'standard'},
            'rules': [_deny_secret_writes()], 'task_classes': ('write_repo',)}


def test_a_workdir_relative_path_rule_denies_an_absolute_path_inside_the_workdir(tmp_path):
    wd = str(tmp_path)
    target = os.path.join(wd, 'secret', 'key.txt')
    actions, unclassified = C.canonicalise('Write', {'file_path': target}, {'workdir': wd})
    assert not unclassified
    assert actions[0].paths == ('secret/key.txt',)
    assert E.evaluate_item(actions[0], _ctx())['decision'] == 'DENY'


def test_a_path_outside_the_workdir_is_not_read_as_inside_it(tmp_path):
    wd = tmp_path / 'work'
    wd.mkdir()
    outside = str(tmp_path / 'secret' / 'key.txt')
    actions, _ = C.canonicalise('Write', {'file_path': outside}, {'workdir': str(wd)})
    # never rewritten to a relative path that a workdir-relative rule could match
    assert not any(p == 'secret/key.txt' for p in actions[0].paths)
    assert E.evaluate_item(actions[0], _ctx())['decision'] != 'DENY'
