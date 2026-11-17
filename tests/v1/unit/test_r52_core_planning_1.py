"""R52 probes for archeus/core/planning/validate.py and archeus/core/verification
(evidence.py weakening and diff parsing, reviewer.py verdict and independence).

Estimate (written before the work): low 2 h, likely 3 h, high 5 h.

Inputs are the ones a model or a repository can shape: plan graphs with cycles, self
edges, repeated labels and Unicode labels; path globs spelled in two Unicode forms;
diffs with quoted paths, removed and re-added tests, skip markers, raised thresholds,
very long lines and a diff over the byte cap.
"""

import json

import pytest

from archeus.core.planning import validate as V
from archeus.core.verification import evidence as E
from archeus.core.verification import reviewer as RV

SHA = 'a' * 40


def task(key, depends_on=(), **kw):
    t = {'key': key, 'title': 'title ' + key, 'objective': 'objective ' + key, 'kind': 'code',
         'depends_on': list(depends_on), 'estimate': 2, 'acceptance': [
             {'text': 'tests pass', 'check': 'automatic'}]}
    t.update(kw)
    return t


@pytest.mark.xfail(strict=True, reason='validate.py:95-101 _plain folds case but not Unicode form, so a name '
                   'in NFC and the same name in NFD (one file on macOS) are judged to differ and two '
                   'tasks that write it can run in parallel')
def test_the_same_name_in_two_unicode_forms_overlaps():
    assert V.overlap('café.txt', 'café.txt') is True


def test_globs_that_name_different_files_do_not_overlap_and_case_folds_on_every_platform():
    assert V.overlap('lib/*.py', 'lib2/x.py') is False
    assert V.overlap('SRC/A.py', 'src/a.py') is True
    assert V.overlap('src/**', 'src/x/y.py') is True


def test_a_self_dependency_is_reported_and_is_not_a_cycle():
    got = V.problems([task('t1', ['t1'])])
    assert 'task t1 depends on itself' in got
    assert V.find_cycle([task('t1', ['t1'])]) is None


def test_a_two_task_cycle_is_reported_as_a_path_with_the_first_repeated():
    got = V.problems([task('t1', ['t2']), task('t2', ['t1'])])
    assert any(p.startswith('the dependencies form a cycle: ') and p.endswith('t1') for p in got)


def test_repeated_labels_are_reported_and_the_cycle_check_is_skipped():
    got = V.problems([task('t1', ['t2']), task('t1'), task('t2', ['t1'])])
    assert 'task labels repeat: t1' in got
    assert not any('cycle' in p for p in got)


def test_a_plan_over_the_task_cap_is_refused():
    tasks = [task('t%d' % i) for i in range(V.MAX_TASKS + 1)]
    assert 'a plan has at most %d tasks' % V.MAX_TASKS in V.problems(tasks)


def test_an_empty_plan_has_no_tasks_to_run():
    assert V.problems([]) == ['a plan has at least one task']


def test_a_label_with_a_zero_width_or_a_newline_is_not_a_label():
    zero_width = 't​1'
    got = V.problems([task(zero_width), task('t2\nx')])
    assert got.count('every task has a label') == 1


def test_a_long_dependency_chain_is_walked_without_hitting_the_recursion_limit():
    n = 1500
    chain = [task('t%d' % i, ['t%d' % (i + 1)] if i + 1 < n else []) for i in range(n)]
    assert V.find_cycle(chain) is None
    assert [t['key'] for t in V.order(chain)][0] == 't%d' % (n - 1)


def test_order_puts_each_task_after_what_it_depends_on_and_keeps_the_rest_in_place():
    tasks = [task('a', ['c']), task('b'), task('c')]
    got = [t['key'] for t in V.order(tasks)]
    assert got == ['b', 'c', 'a']


def test_a_quoted_path_with_octal_escapes_is_unquoted_in_the_diff_header():
    diff = ('diff --git "a/tests/caf\\303\\251_test.py" "b/tests/caf\\303\\251_test.py"\n'
            '--- "a/tests/caf\\303\\251_test.py"\n+++ "b/tests/caf\\303\\251_test.py"\n'
            '@@ -1 +1 @@\n-assert x\n+assert y\n')
    files = E._parse_diff(diff)
    assert files[0]['path'] == 'tests/café_test.py'


def test_a_removed_line_that_looks_like_a_header_is_content_not_a_header():
    diff = ('diff --git a/tests/test_a.py b/tests/test_a.py\n--- a/tests/test_a.py\n'
            '+++ b/tests/test_a.py\n@@ -1,2 +1 @@\n--- a/other.py\n-assert x\n')
    f = E._parse_diff(diff)[0]
    assert f['path'] == 'tests/test_a.py'
    assert f['hunks'][0][0] == ['-- a/other.py', 'assert x']


def test_a_deleted_test_file_is_a_finding():
    diff = ('diff --git a/tests/test_a.py b/tests/test_a.py\ndeleted file mode 100644\n'
            '--- a/tests/test_a.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-assert x\n')
    assert E.weakening(diff) == ['test file deleted: tests/test_a.py']


def test_a_test_removed_and_not_named_again_is_a_finding_and_renamed_back_is_not():
    gone = ('diff --git a/tests/test_a.py b/tests/test_a.py\n--- a/tests/test_a.py\n'
            '+++ b/tests/test_a.py\n@@ -1 +0,0 @@\n-def test_one():\n')
    back = gone + '@@ -5 +5 @@\n-x = 1\n+def test_one():\n'
    assert E.weakening(gone) == ['test removed: tests/test_a.py::test_one']
    assert not any(f.startswith('test removed') for f in E.weakening(back))


def test_a_skip_marker_added_and_a_raised_timeout_are_findings():
    diff = ('diff --git a/tests/test_a.py b/tests/test_a.py\n--- a/tests/test_a.py\n'
            '+++ b/tests/test_a.py\n@@ -1,2 +1,2 @@\n-timeout = 5\n+timeout = 500\n'
            '+@pytest.mark.skip\n')
    got = E.weakening(diff)
    assert any(f.startswith('timeout raised: tests/test_a.py (5 -> 500)') for f in got)
    assert any(f.startswith('skip/xfail/only marker added') for f in got)


def test_a_line_over_the_length_cap_is_counted_as_not_inspected():
    long_line = '+' + 'x' * (E._LINE_MAX + 1)
    diff = ('diff --git a/tests/test_a.py b/tests/test_a.py\n--- a/tests/test_a.py\n'
            '+++ b/tests/test_a.py\n@@ -0,0 +1 @@\n' + long_line + '\n')
    assert E.weakening(diff) == ['1 changed line(s) too long to inspect: tests/test_a.py']


class _Node:
    def __init__(self, diff):
        self._diff = diff

    def git_diff(self, root, base, revision, limit):
        return self._diff


def test_a_diff_over_the_byte_cap_is_cut_and_the_report_stays_within_its_size_cap():
    body = ''.join('-assert %d\n' % i for i in range(E._DIFF_BYTES // 8))
    diff = ('diff --git a/tests/test_a.py b/tests/test_a.py\n--- a/tests/test_a.py\n'
            '+++ b/tests/test_a.py\n@@ -1,400000 +0,0 @@\n' + body)
    report = E.weakening_check(_Node(diff), '/repo', SHA, SHA)
    assert report is not None
    assert report['findings'][0].startswith('Diff cut:')
    assert len(json.dumps(report, ensure_ascii=False).encode('utf-8')) <= E._REPORT_BYTES


def test_an_accepting_review_that_lists_missing_requirements_is_refused():
    assert RV.check({'verdict': 'accept', 'requirements_missing': ['r1']}) == [
        'an accepting review lists missing requirements']
    assert RV.check({'verdict': 'reject', 'requirements_missing': ['r1']}) == []


@pytest.mark.parametrize('reviewer,executed,want', [
    (('claude_code', 'acc1', 'opus'), [('claude_code', 'acc1', 'sonnet')], True),
    (('claude_code', 'acc1', 'opus'), [('claude_code', 'acc1', 'opus')], False),
    (('claude_code', 'acc1', None), [('claude_code', 'acc1', 'sonnet')], False),
    (('codex', 'acc1', 'opus'), [('claude_code', 'acc1', 'opus')], True)])
def test_a_reviewer_on_the_same_resource_as_an_execution_is_not_independent(reviewer, executed, want):
    assert RV.independent(reviewer, executed) is want
