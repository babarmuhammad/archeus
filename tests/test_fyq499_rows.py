from archeus.api import auth


def test_fyq499_a_proof_admitted_after_the_fifth_failure_and_revoke_is_refused():
    su = auth.StepUpFailures()
    device = 'dvc_race'
    for _ in range(4):
        assert su.begin(device)
        assert su.failed(device) is False
        su.end(device)
    assert su.begin(device)                  # the 5th proof, still in flight
    assert su.failed(device) is True         # it is the revoking failure
    assert su.begin(device) is False         # a 6th proof must not start: no reset after the revoke
