"""fyq631 2381-F2 and 2381-F3: dot-run and parent-step spellings in policy.rules.

The Windows and POSIX rules are reached by swapping the rules module's `os` for a stub that
carries only `name` (rules reads nothing else from os), so the global os module, and pytest's
own path handling, stay untouched. Windows behaviour is pinned elsewhere and not changed here.
"""
import os
import sys
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest  # noqa: E402

from archeus.core.policy import rules as R  # noqa: E402


def _as(monkeypatch, name):
    monkeypatch.setattr(R, 'os', SimpleNamespace(name=name))


@pytest.fixture
def nt(monkeypatch):
    _as(monkeypatch, 'nt')


@pytest.fixture
def posix(monkeypatch):
    _as(monkeypatch, 'posix')


# 2381-F2: a run of three or more dots is a name to _relative, but _clean rewrites it on Windows

# fyq639 (owner decision 116) changed these: on Windows a dot run is the parent, so the pins now
# hold for POSIX only (the old "not a parent step on either OS" pin contradicted the decision).
@pytest.mark.parametrize('run', ['...', '....', '.....'])
def test_fyq631_f2_a_dot_run_is_not_a_parent_step_on_posix(posix, run):
    assert R._parent_step(run) is False


@pytest.mark.parametrize('run', ['...', '....'])
def test_fyq631_f2_windows_clean_rewrites_a_dot_run_to_the_parent(nt, run):
    assert R._clean('a/%s/x' % run) == 'a/../x'
    assert R._relative('a/%s/x' % run) is False


def test_fyq631_f2_posix_clean_keeps_a_dot_run_as_a_name(posix):
    assert R._clean('a/.../x') == 'a/.../x'
    assert R._relative('a/.../x') is True


# 2381-F3: on POSIX a space is a name character, so `.. ` is a directory name, not the parent

def test_fyq631_f3_posix_space_padded_dot_segment_is_a_name_inside_the_base(posix):
    assert R.inside('a/.. /x', 'a/**') is True
    assert R._parent_step('.. ') is False


def test_fyq631_f3_posix_plain_parent_step_still_refused(posix):
    assert R.inside('a/../x', 'a/**') is False
    assert R._parent_step('..') is True
