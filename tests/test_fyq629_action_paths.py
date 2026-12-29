import os
import sys
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq629-home-')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'cc')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest  # noqa: E402

from archeus.core.domain.actions import Action  # noqa: E402


# FYQ-629 (triage 2375-F12): Action.paths takes any text member, so a path that
# climbs out of the repository is accepted at construction. The policy engine is
# meant to judge it (outside its boundary -> ASK/DENY), and pinned tests construct
# such Actions on purpose, so this stays xfail(strict) until the owner decides.
@pytest.mark.xfail(strict=True, reason='FYQ-629: Action.paths accepts ../ (OWNER decision; pinned tests need it)')
def test_action_paths_refuse_a_parent_segment():
    with pytest.raises(ValueError):
        Action(action_class='write_repo', target='x', paths=('../secrets/x',))
