"""OWNER pins from triage fyq1026 (Qwen T-2560 #7, T-2557 F4). Strict xfail: findings not fixed.

OWNER T-2560 #7: nd0 child_env puts probe_root/bin, inside the child's own writable folder, ahead
of System32 on PATH, so child 1 can plant a program that child 2 resolves. Recommendation: drop
the bin entry (the launch uses the absolute staged path) or put System32 first; this changes the
PATH pinned by test_nd0_probe.py::test_..._child_env, so the owner decides.

OWNER T-2557 F4: appcontainer_spec.pipe_acl returns English sentences, not an ACE set, so nothing
can check a NULL DACL or an AppContainer-SID allow. Recommendation: return the ACE tuples from
isolation's constants once the AppContainer SID is derivable, or raise NotImplementedError until then."""
from pathlib import Path

import pytest

from archeus.node import appcontainer_spec as spec
from tools.pv20_appc import nd0_probe as P


@pytest.mark.xfail(strict=True, reason='OWNER: child_env puts a child-writable probe bin dir '
                   'ahead of System32 on PATH, so a planted program can be resolved')
def test_the_child_path_holds_no_child_writable_directory(tmp_path):
    root = Path(tmp_path) / 'probe'
    assert str(root / 'bin') not in P.child_env(root, 1)['PATH']


@pytest.mark.xfail(strict=True, reason='OWNER: pipe_acl is prose, not an ACE set a checker can '
                   'compare; no deny set means no NULL DACL or AppContainer-SID check')
def test_the_pipe_acl_states_its_forbidden_principals_as_data():
    acl = spec.pipe_acl()
    assert isinstance(acl.get('forbid_sids'), tuple) and acl['forbid_sids']
