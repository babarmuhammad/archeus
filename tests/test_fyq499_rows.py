import pytest

from archeus.api import auth


@pytest.mark.xfail(strict=True, reason='OWNER: routes._revoke_locked_out resets the count while a proof '
                   'is still reserved; decision pending, see run record triage-r56-fyq499')
def test_fyq499_a_proof_admitted_after_the_fifth_failure_and_revoke_is_refused():
    su = auth.StepUpFailures()
    device = 'dvc_race'
    for _ in range(4):
        assert su.begin(device)
        assert su.failed(device) is False
        su.end(device)
    assert su.begin(device)                  # the 5th proof, still in flight
    assert su.failed(device) is True         # it is the revoking failure
    su.reset(device)                         # what _revoke_locked_out does after the revoke lands
    assert su.begin(device) is False         # a 6th proof must not start
