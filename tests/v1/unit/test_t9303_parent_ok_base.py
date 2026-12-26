"""T-3218: a fixture base spelled with a trailing separator silently refuses every legitimate N2 parent.

Source slice under test: tools/pv20_mxc/native/n2_check.py lines 73 (SAFE_PARENT),
111-115 (fixture_base()) and 118-126 (parent_ok());
n4_check.py calls this same parent_ok and must not be edited here.

The defect: parent_ok compares the operator's declared base as a string, spelled exactly
as it was set. A base written the way Windows operators and .bat files write directories
(`set ARCHEUS_FIXTURE_BASE=D:\\archeus-worktrees\\pv20-fixtures\\`, trailing separator
included) makes the comparison unsatisfiable: SAFE_PARENT admits the trailing `\\` into
the base's own text, but then `low == base` is impossible for a canonical parent (no
trailing separator) and `low.startswith(base + '\\')` asks for a DOUBLED separator, which
the parent-side checks refuse two lines earlier anyway. Every legitimate parent is
refused. Fails closed, so nobody noticed.

Probes:
  1) trailing-separator base still admits its own children and the canonical base
     itself — RED before the fix (both False: the whole finding).
  2) forward-slashed base admits its canonical child — RED before the fix; the shape a
     POSIX-authored script or a copied JSON path produces.
  3) a base that names no canonical directory ('D:\\', 'D:\\.', 'D:\\..',
     'D:pv20-fixtures') admits nothing at all — the widening pin: the fix must
     normalise AND re-check the base against SAFE_PARENT, not simply strip.
     GREEN before and after; catches a fix that strips the base into a drive-relative
     or non-canonical prefix and quietly widens the gate.
  3b) the refusal list of test_pv20_n2_check.py:56-71 stays refused under BOTH the
     ordinary base and the trailing-separator base — proves the parent-side checks are
     untouched and normalising the base buys the fix nothing it must not buy.
"""

import pytest

from tools.pv20_mxc.native import n2_check as n2

REAL_PARENT_OK = n2.parent_ok


@pytest.fixture(autouse=True)
def fixture_base_env(monkeypatch):
    monkeypatch.setenv('ARCHEUS_FIXTURE_BASE', 'D:\\archeus-worktrees\\pv20-fixtures')


# ---------------------------------------------------------------- the defect: base spelling

def test_a_base_written_with_its_trailing_separator_still_admits_its_own_children(monkeypatch):
    monkeypatch.setenv('ARCHEUS_FIXTURE_BASE', 'D:\\archeus-worktrees\\pv20-fixtures\\')
    assert n2.parent_ok('D:\\archeus-worktrees\\pv20-fixtures\\run')
    assert n2.parent_ok('D:\\archeus-worktrees\\pv20-fixtures')


def test_a_base_written_with_forward_slashes_admits_its_children_too(monkeypatch):
    monkeypatch.setenv('ARCHEUS_FIXTURE_BASE', 'D:/archeus-worktrees/pv20-fixtures/')
    assert n2.parent_ok('D:\\archeus-worktrees\\pv20-fixtures\\run')


# ---------------------------------------------------------------- the widening pin

@pytest.mark.parametrize('base,parents', [
    ('D:\\', ['D:\\archeus-worktrees\\pv20-fixtures\\run', 'D:\\anything\\at_all', 'D:\\']),
    ('D:\\.', ['D:\\archeus-worktrees\\pv20-fixtures\\run', 'D:\\anything\\at_all', 'D:\\.\\x']),
    ('D:\\..', ['D:\\archeus-worktrees\\pv20-fixtures\\run', 'D:\\anything\\at_all', 'D:\\..\\x']),
    ('D:pv20-fixtures', ['D:\\archeus-worktrees\\pv20-fixtures\\run', 'D:\\anything\\at_all',
                         'D:pv20-fixtures', 'D:pv20-fixtures\\run']),
])
def test_a_base_that_names_no_canonical_directory_admits_nothing_at_all(monkeypatch, base, parents):
    monkeypatch.setenv('ARCHEUS_FIXTURE_BASE', base)
    for parent in parents:
        assert not n2.parent_ok(parent)


# ---------------------------------------------------------------- the refusals survive

REFUSAL_LIST = [
    '', None, 5, 'D:\\', 'D:\\pv20-fixtures', 'D:\\pv20-fixtures\\run',
    'D:\\archeus-worktrees', 'D:\\archeus-worktrees\\archeus-int14',
    'D:\\archeus-worktrees\\_scratch\\pv20-fixtures',
    'D:\\archeus-worktrees\\pv20-fixtures-evil', 'D:\\archeus-worktrees\\pv20-fixturesX\\run', 'D:\\other',
    'C:\\pv20-fixtures', 'pv20-fixtures', 'D:pv20-fixtures', '\\\\host\\share\\pv20-fixtures',
    'D:\\archeus-worktrees\\pv20-fixtures\\', 'D:\\archeus-worktrees\\pv20-fixtures\\\\run', 'D:\\archeus-worktrees\\pv20-fixtures\\..', 'D:\\archeus-worktrees\\pv20-fixtures\\.\\run',
    'D:\\archeus-worktrees\\pv20-fixtures\\..\\other', 'D:\\archeus-worktrees\\pv20-fixtures\\run.', 'D:\\archeus-worktrees\\pv20-fixtures\\run ',
    'D:\\archeus-worktrees\\pv20-fixtures\\a b', 'D:\\archeus-worktrees\\pv20-fixtures\\a&b', 'D:\\archeus-worktrees\\pv20-fixtures\\a^b', 'D:/pv20-fixtures/run',
    'D:\\archeus-worktrees\\pv20-fixtures\\r\u00fcn', '\\\\?\\D:\\archeus-worktrees\\pv20-fixtures',
]


@pytest.mark.parametrize('parent', REFUSAL_LIST, ids=[repr(p) for p in REFUSAL_LIST])
@pytest.mark.parametrize('base', [
    'D:\\archeus-worktrees\\pv20-fixtures',
    'D:\\archeus-worktrees\\pv20-fixtures\\',
], ids=['ordinary-base', 'trailing-separator-base'])
def test_the_refusal_list_of_the_ordinary_base_is_still_refused_under_a_trailing_separator_base(
        monkeypatch, base, parent):
    monkeypatch.setenv('ARCHEUS_FIXTURE_BASE', base)
    assert not n2.parent_ok(parent)
