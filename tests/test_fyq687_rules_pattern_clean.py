import os
import sys
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq687-home-')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'cc')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest  # noqa: E402

from archeus.core.policy import rules  # noqa: E402


@pytest.mark.parametrize('pattern', ['src//x/**', 'src///x/**'])
def test_a_containment_pattern_with_a_doubled_separator_still_contains(pattern):
    assert rules.inside('src/x/a', pattern) is True
