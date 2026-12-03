import os
import sys
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq617-home-')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'cc')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest  # noqa: E402

from archeus.core.domain.actions import Action  # noqa: E402
from archeus.core.policy import rules  # noqa: E402


def _deny(pattern):
    return {'decision': 'DENY', 'match': {'path_glob': [pattern]}}


def _act(*paths):
    return Action(action_class='exec', target='cat', paths=paths)


@pytest.mark.parametrize('spelling', ['docs//notes.md', 'docs///notes.md'])
def test_a_deny_on_a_file_is_hit_by_a_doubled_separator_spelling(spelling):
    assert rules.matches(_deny('docs/notes.md'), _act(spelling))


def test_a_deny_written_with_a_doubled_separator_still_hits_the_plain_path():
    assert rules.matches(_deny('docs//notes.md'), _act('docs/notes.md'))


def test_a_blank_segment_on_windows_leaves_a_doubled_separator_that_is_collapsed(monkeypatch):
    monkeypatch.setattr(rules.os, 'name', 'nt')
    assert rules.matches(_deny('docs/notes.md'), _act('docs/ //notes.md'))


def test_a_doubled_separator_inside_a_containment_glob_stays_contained():
    assert rules.inside('docs//notes.md', 'docs/**') is True
    assert rules.inside('docs//../../etc/x', 'docs/**') is False
