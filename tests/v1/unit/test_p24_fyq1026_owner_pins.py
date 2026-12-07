"""OWNER pins from triage fyq1026 (Qwen T-2560 #7, T-2557 F4). Strict xfail: findings not fixed.

OWNER T-2560 #7: nd0 child_env puts probe_root/bin, inside the child's own writable folder, ahead
of System32 on PATH, so child 1 can plant a program that child 2 resolves. Recommendation: drop
the bin entry (the launch uses the absolute staged path) or put System32 first; this changes the
PATH pinned by test_nd0_probe.py::test_..._child_env, so the owner decides.

OWNER T-2557 F4: appcontainer_spec.pipe_acl returns English sentences, not an ACE set, so nothing
can check a NULL DACL or an AppContainer-SID allow. Recommendation: return the ACE tuples from
isolation's constants once the AppContainer SID is derivable, or raise NotImplementedError until then."""
import json
import types
from pathlib import Path

import pytest

from archeus.node import appcontainer_spec as spec
from tools.pv20_appc import nd0_probe as P
from v1.unit.test_nd0_probe import OWNER, FakeBindings, real_cli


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


@pytest.mark.xfail(strict=True, reason='OWNER: a profile-create failure is a setup problem, '
                   'recorded as FAIL (containment refuted) instead of INCONCLUSIVE')
def test_a_setup_failure_before_any_child_is_not_a_containment_fail(tmp_path, monkeypatch):
    class NoProfile(FakeBindings):
        def create_profile(self, name):
            raise P.ProbeStepError('profile create', 5)

    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    rec_path = tmp_path / 'rec.json'
    P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(rec_path)],
           bindings_factory=lambda: NoProfile(root), owner=lambda: OWNER)
    assert json.loads(rec_path.read_text(encoding='utf-8'))['verdict'] == 'INCONCLUSIVE'


@pytest.mark.xfail(strict=True, reason='OWNER: pipe_path takes any nonce; a non-hex nonce '
                   'lets a peer steer the pipe name')
def test_the_pipe_nonce_is_refused_unless_it_is_hex():
    binding = types.SimpleNamespace(core_instance='core1', execution_id='exec1', process_seq=3)
    with pytest.raises(ValueError):
        spec.pipe_path(binding, 'not-hex!')


@pytest.mark.xfail(strict=True, reason='OWNER: launch order has no failure rule, so a failed '
                   'assign can still be followed by resume')
def test_the_launch_order_names_an_abort_for_a_failed_assign():
    order = spec.launch_spec(['cli'], 'C:/w', {})['order']
    assert any('abort' in str(step) for step in order)


@pytest.mark.xfail(strict=True, reason='OWNER: appcontainer_spec.CAPABILITIES is the empty tuple, '
                   'which mxc reads as "no route"; the same name is a different set there')
def test_the_spec_capabilities_do_not_reuse_the_no_route_meaning():
    assert spec.CAPABILITIES != ()
