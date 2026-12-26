import pytest

from tools.pv20_mxc.native.common import Recorder


@pytest.mark.xfail(strict=True, reason='OWNER: test_recorder_all_pass_exits_zero pins exit 0 '
                   'after 2 of 13 N1 cases; exit_code never checks required coverage')
def test_exit_code_refuses_a_run_that_skipped_required_cases(capsys):
    rec = Recorder('N1')
    rec.record('positive-controls', 'PASS')
    rec.record('launcher-death', 'PASS')
    assert rec.exit_code() == 2
