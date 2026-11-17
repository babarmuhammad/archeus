"""R52 probes for archeus/core/execution: canonical.py (_glob_base, command(), git and ssh
tables), origin.py (AUTOMATION), manager.py (_seconds, _inside, _facts_from, line_of) and
checkpoint.py (_files_changed).

Every defect below is a strict xfail that names its file:line. Nothing here fixes source.
The Bash-tool calls go through canonicalise() directly: canonicalise_hook sends Bash to the
allowlist first, so command() is the module's own behaviour, not the hook's.
"""

import os

import pytest

from archeus.core.execution import canonical as C
from archeus.core.execution import checkpoint as K
from archeus.core.execution import manager as M
from archeus.core.execution import origin as O

WD = os.path.abspath('workspace-root')
CTX = {'workdir': WD, 'branch': 'archeus/m/t', 'remotes': {'origin': 'github.com'}}


def canon(tool, tool_input):
    actions, unclassified = C.canonicalise(tool, tool_input, CTX)
    return actions, unclassified


def targets(actions):
    return {p for a in actions for p in (a.paths or ())}


@pytest.mark.parametrize('pattern', ['src/**/../../*', 'src/*/../../*', 'src\\**\\..\\..\\*'])
def test_a_dotdot_after_a_wildcard_is_not_judged_as_inside_the_wildcard_prefix(pattern):
    actions, _ = canon('Glob', {'pattern': pattern})
    assert 'src' not in targets(actions)


def test_a_dotdot_after_a_wildcard_that_stays_inside_is_still_inside():
    actions, unclassified = canon('Glob', {'pattern': 'src/*/../x'})
    assert unclassified is False
    assert all(not p.startswith(('..', '/')) for p in targets(actions))


def test_read_of_a_dotdot_after_a_literal_double_star_resolves_to_where_it_points():
    actions, unclassified = canon('Read', {'file_path': 'src/**/../../x'})
    assert unclassified is False
    assert [a.paths for a in actions] == [('x',)]


def test_grep_path_is_the_judged_base_and_its_glob_filter_does_not_move_it():
    actions, unclassified = canon('Grep', {'path': 'src', 'pattern': 'x', 'glob': '**/../../*'})
    assert unclassified is False
    assert [a.paths for a in actions] == [('src',)]


@pytest.mark.parametrize('flagged,bare', [
    ('kubectl --namespace prod delete pod web', 'kubectl delete pod web'),
    ('kubectl -n prod delete pod web', 'kubectl delete pod web'),
    ('kubectl --namespace=prod delete pod web', 'kubectl delete pod web'),
    ('kubectl --context x -n prod apply -f a.yaml', 'kubectl apply -f a.yaml'),
    ('kubectl -n prod get pods', 'kubectl get pods')])
def test_kubectl_leading_global_options_do_not_change_the_class(flagged, bare):
    got, _ = canon('Bash', {'command': flagged})
    want, _ = canon('Bash', {'command': bare})
    assert [a.action_class for a in got] == [a.action_class for a in want]


def test_kubectl_delete_behind_a_global_option_is_destructive():
    actions, _ = canon('Bash', {'command': 'kubectl -n prod delete pod web'})
    assert [a.action_class for a in actions] == ['destructive']


@pytest.mark.parametrize('cmd,cls', [
    ('git remote remove origin', 'destructive'), ('git remote rm origin', 'destructive'),
    ('git remote prune origin', 'destructive'), ('git remote rename origin up', 'write_repo'),
    ('git remote set-url origin x', 'write_repo'), ('git remote add up x', 'write_repo'),
    ('git remote -v', 'read')])
def test_git_remote_verbs_that_change_config_are_not_reads(cmd, cls):
    actions, _ = canon('Bash', {'command': cmd})
    assert [a.action_class for a in actions] == [cls]


@pytest.mark.parametrize('cmd,cls', [
    ('git branch -f main HEAD', 'write_repo'), ('git branch -m old new', 'write_repo'),
    ('git branch -M main', 'write_repo'), ('git branch -c a b', 'write_repo'),
    ('git branch -u origin/main', 'write_repo'), ('git branch feature', 'write_repo'),
    ('git branch -fD main', 'destructive'), ('git branch -d old', 'destructive'),
    ('git branch', 'read'), ('git branch -a', 'read'), ('git branch --list "x*"', 'read')])
def test_git_branch_forms_that_move_copy_or_create_a_ref_are_not_reads(cmd, cls):
    actions, _ = canon('Bash', {'command': cmd})
    assert [a.action_class for a in actions] == [cls]


@pytest.mark.xfail(strict=True, reason='canonical.py:778-779 the ssh host is read only from a word with '
                   '@ or :, so a bare host gives host None')
def test_ssh_with_a_bare_host_names_that_host():
    actions, _ = canon('Bash', {'command': 'ssh build.example.invalid'})
    assert actions[0].host == 'build.example.invalid'


@pytest.mark.xfail(strict=True, reason='origin.py:11 claude.md is root-only, unlike the nested '
                   'forms that are pinned (.envrc, .git/hooks), so a nested CLAUDE.md is not automation')
@pytest.mark.parametrize('path', ['packages/app/CLAUDE.md', 'docs/claude.md'])
def test_a_nested_claude_md_is_automation(path):
    assert O.automation(path) is True


@pytest.mark.parametrize('value', [True, False, 0, -1, float('inf'), float('nan'), '5', None])
def test_seconds_refuses_a_non_positive_or_non_finite_or_non_numeric_value(value):
    with pytest.raises(ValueError):
        M._seconds('grace_s', value)


def test_seconds_keeps_a_positive_float_as_it_is():
    assert M._seconds('grace_s', 2.5) == 2.5


def test_inside_refuses_a_dotdot_escape_and_a_nul_and_accepts_a_child():
    root = WD
    assert M._inside(os.path.join(root, 'a'), root) is True
    assert M._inside(os.path.join(root, 'a', '..', '..', 'x'), root) is False
    assert M._inside('a\x00b', root) is False


def test_facts_from_keeps_a_decision_redacted_and_the_last_error():
    secret = 'sk-' + 'ant-' + 'x' * 20
    p = {'decisions': [], 'last_error': None}
    M._facts_from({'type': 'assistant', 'text': 'DECISION: use %s\nplain line' % secret}, p)
    M._facts_from({'type': 'error', 'text': 'boom'}, p)
    assert len(p['decisions']) == 1
    assert secret not in p['decisions'][0]
    assert p['last_error'] == 'boom'


def test_line_of_redacts_a_secret_in_a_tool_command():
    secret = 'sk-' + 'ant-' + 'y' * 20
    got = M.line_of({'type': 'tool', 'name': 'Bash', 'input': {'command': 'echo ' + secret}})
    assert got.startswith('tool Bash: ')
    assert secret not in got


def test_files_changed_past_the_cap_says_how_many_are_left_out():
    facts = {'files_changed': ['M f%d' % i for i in range(40)], 'files_changed_total': 600}
    out = K._files_changed(facts, ())
    assert len(out) == K.MAX_ITEMS
    assert out[-1] == '… and 571 more'
