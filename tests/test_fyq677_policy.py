"""fyq677: T-2485 findings #1 (containment read a dot-prefixed boundary pattern raw),
#2 (the $DATA stream widening kept to path_glob, not paths) and the owner-held
segment and empty-pattern rules (#3, #5), pinned as strict xfail. The plain interior
'./' collapse of #3 landed with T-3178 (a4e22dcc); its space-padded Windows spelling
is still the owner's (Q-R60-POL617)."""

import contextlib
import os

import pytest

from archeus.core.domain.actions import Action
from archeus.core.policy import rules as R


@contextlib.contextmanager
def _nt():
    saved, os.name = os.name, 'nt'
    try:
        yield
    finally:
        os.name = saved


@pytest.mark.xfail(strict=True, reason='OWNER: test_dot_slash_pattern_fails_closed pins a '
                   'dot-prefixed boundary as not contained (T-2485 #1)')
def test_pin_a_boundary_written_with_a_dot_prefix_contains_its_paths():
    assert R.inside('src/a.py', './src/**') is True


def test_a_restrictive_paths_deny_also_reads_the_stream_spelling_on_windows():
    rule = {'decision': 'DENY', 'match': {'paths': ['secrets/notes.txt']}}
    act = Action(action_class='write_repo', target='x', paths=('secrets/notes.txt:$DATA',))
    with _nt():
        assert R.matches(rule, act)


def test_pin_a_dot_segment_collapses_to_the_same_spelling():
    assert R._clean('secrets/./prod.yaml') == 'secrets/prod.yaml'


@pytest.mark.xfail(strict=True, reason='OWNER (Q-R60-POL617): a space-padded dot segment '
                   'stays a/./b on Windows, pinned at tests/test_fyq426_rows.py:41')
def test_pin_a_space_padded_dot_segment_collapses_on_windows():
    with _nt():
        assert R._clean('./a/ . /b') == 'a/b'


@pytest.mark.xfail(strict=True, reason='OWNER (Q-R60-POL617): the space-padded dot '
                   'spelling of a denied path is not read as that path on Windows')
def test_pin_a_deny_reads_the_space_padded_dot_spelling_on_windows():
    rule = {'decision': 'DENY', 'match': {'paths': ['docs/notes.md']}}
    act = Action(action_class='write_repo', target='x', paths=('docs/ . /notes.md',))
    with _nt():
        assert R.matches(rule, act)


@pytest.mark.xfail(strict=True, reason='OWNER: an empty cleaned pattern matches an empty '
                   'value (T-2485 #5)')
def test_pin_an_empty_pattern_does_not_allow_an_empty_path():
    rule = {'decision': 'ALLOW', 'match': {'paths': ['./']}}
    act = Action(action_class='read', target='x', paths=('',))
    assert R.matches(rule, act) is False
