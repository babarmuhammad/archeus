"""fyq639 (owner decision 116): on Windows every dot-only segment of length >= 2 is a parent step.

`_parent_step` is the one place the platform is read for this. The Windows and POSIX rules are
reached by swapping the rules module's `os` for a stub that carries only `name`, as fyq631 does.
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


@pytest.mark.parametrize('run', ['..', '...', '....', '.....'])
def test_fyq639_windows_dot_only_segment_of_length_two_or_more_is_the_parent(nt, run):
    assert R._parent_step(run) is True


@pytest.mark.parametrize('run', ['...', '....', '.....'])
def test_fyq639_windows_dot_run_contains_the_base_escape(nt, run):
    assert R.inside('a/%s/x' % run, 'a/**') is False
    assert R.inside('a/%s/x' % run, 'a/**') == R.inside('a/../x', 'a/**')


@pytest.mark.parametrize('spaced', ['.. ', '.. .', '..  '])
def test_fyq639_windows_space_containing_dot_segment_stays_the_parent(nt, spaced):
    assert R._parent_step(spaced) is True


@pytest.mark.parametrize('segment', ['.', '.a', 'a..', '..a', '.a.', 'a...b', 'x'])
def test_fyq639_windows_segment_with_a_non_dot_char_is_not_a_parent(nt, segment):
    assert R._parent_step(segment) is False


@pytest.mark.parametrize('run', ['...', '....', '.....'])
def test_fyq639_posix_dot_run_is_still_a_plain_name(posix, run):
    assert R._parent_step(run) is False
    assert R.inside('a/%s/x' % run, 'a/**') is True
    assert R.inside('a/../x', 'a/**') is False
