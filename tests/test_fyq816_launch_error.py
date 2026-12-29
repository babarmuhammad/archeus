from v1.unit.test_gaps_core_sessions_service import S, rig  # noqa: F401


def test_a_node_failure_with_no_recorded_error_is_still_a_failed_launch(rig):
    s = rig.session(launch_seq=5)
    rig.term.fail = 'the terminal would not open'
    rig.answer(S.launched, {})
    out = rig.service._launch(s.id)
    assert out['launched'] is False
    assert out['error'] == 'the terminal would not open'
