"""T-1619: the uncovered branches of archeus/core/verification/evidence.py, the baseline
run labels, the test-file shapes and the bound regex (lines 130-194, and _bounds).

test_gaps_core_verification_evidence.py already covers changes_check (no base, a None
diff, an empty diff, a real diff with the file list cut at fifty), and
test_verification_baseline.py covers with_base for a failed and a passing check and a
missing base. This file adds base_of's shape, the label of a None detail, the shapes of
the python and TypeScript test files, and the bound regex. Pure functions: no node, no
git, no process, no database.
"""

from archeus.core.verification import evidence

BASE = 'd' * 40


def test_base_of_keeps_exactly_six_keys_and_no_label_for_an_unknown_result():
    b = evidence.base_of({'result': 'skipped', 'exit_code': 0, 'output_sha256': 'h',
                          'detail': 'd', 'name': 'x'}, BASE)
    assert b == {'revision': BASE, 'result': 'skipped', 'exit_code': 0, 'output_sha256': 'h',
                 'detail': 'd', 'label': None}
    assert evidence.base_of({'result': 'pass'}, BASE)['label'] == 'regressed'
    assert evidence.base_of({'result': 'fail'}, BASE)['label'] == \
        evidence.BASE_LABELS['fail']


def test_a_failed_check_with_no_detail_still_names_the_base_run_label():
    check = {'name': 'pytest', 'kind': 'command', 'result': 'fail', 'detail': None}
    out = evidence.with_base(check, evidence.base_of({'result': 'fail'}, BASE))
    assert out['detail'].endswith('; also fails in a clean base checkout (%s)' % BASE[:12])
    assert out['result'] == 'fail' and out['baseline']['revision'] == BASE


def test_the_python_test_file_shape_matches_test_files_and_nothing_else():
    py = evidence._SHAPES['py']['file']
    for path in ('test_x.py', 'pkg/test_x.py', 'x_test.py', 'conftest.py',
                 'tests/helper.py', 'test/a/b.py'):
        assert py.search(path), path
    for path in ('src/testing_utils.py', 'src/app.py', 'src/mytest_x.py'):
        assert not py.search(path), path


def test_the_typescript_test_file_shape_matches_specs_and_test_trees_only():
    ts = evidence._SHAPES['ts']['file']
    for path in ('src/a.test.ts', 'src/a.spec.tsx', 'src/a.test.mjs', '__tests__/a.ts',
                 'web/__tests__/x/b.js'):
        assert ts.search(path), path
    for path in ('src/testing.ts', 'src/a.ts'):
        assert not ts.search(path), path


def test_the_bound_regex_reads_equals_colon_and_call_forms_with_underscores():
    assert evidence._bounds('timeout = 30') == {'timeout': 30.0}
    assert evidence._bounds('deadline: 1_500') == {'deadline': 1500.0}
    assert evidence._bounds('tolerance(0.5)') == {'tolerance': 0.5}
    assert evidence._bounds('threshold_ms = 250') == {'threshold': 250.0}
    assert evidence._bounds('"timeout": 5') == {'timeout': 5.0}
    assert evidence._bounds('timeout = 1\nthreshold = 2') == {'timeout': 1.0, 'threshold': 2.0}
