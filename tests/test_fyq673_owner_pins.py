"""fyq673: owner pins. A strict xfail records a finding that needs an owner ruling.

`git --exec-path=<dir>` is skipped as a plain global option, so a network
subcommand behind it is classified as an ordinary `web` action. Dropping that
skip conflicts with tests/v1/unit/test_gaps_core_execution_canonical_b.py
(`git --exec-path=/x log` must stay a read). Owner decides; this xfail flips
to a failure once the classifier refuses the network form, so the pin is removed then.
"""

import pytest

from archeus.core.execution import canonical as C


@pytest.mark.xfail(strict=True, reason='OWNER: --exec-path=<dir> is skipped, so a fetch behind it is web; '
                   'pinned for log by test_gaps_core_execution_canonical_b.py:125')
def test_a_network_git_behind_exec_path_is_not_an_ordinary_web_action(tmp_path):
    ctx = {'workdir': str(tmp_path), 'branch': 'archeus/m/t', 'remotes': {'origin': 'github.com'}}
    actions, unclassified = C.command('git --exec-path=/x fetch https://h/r.git', ctx)
    assert unclassified is True or all(a.action_class != 'web' for a in actions), \
        [(a.action_class, a.target) for a in actions]
