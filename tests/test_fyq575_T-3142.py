"""T-3142: `git -p` / `git --paginate` forces the pager, a program the classifier
never reads, so it must not be judged a plain `read`."""
import pytest

from archeus.core.execution import canonical as C


@pytest.mark.parametrize('cmd', ['git -p log', 'git --paginate status', 'git --paginate diff'])
def test_paginate_is_not_judged_read(cmd):
    actions, unc = C.canonicalise('Bash', cmd, {})
    assert unc is True, (cmd, [(a.action_class, a.target) for a in actions])
    assert actions[0].action_class == 'exec', (cmd, actions[0].action_class)


@pytest.mark.parametrize('cmd', ['git --no-pager log', 'git -P log', 'git log'])
def test_paging_off_or_plain_log_is_still_a_read(cmd):
    actions, unc = C.canonicalise('Bash', cmd, {})
    assert unc is False, (cmd, [(a.action_class, a.target) for a in actions])
    assert actions[0].action_class == 'read', (cmd, actions[0].action_class)
