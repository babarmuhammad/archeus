import logging


def test_a_failing_done_callback_leaves_its_traceback_in_the_log(caplog):
    from archeus.cli._api import endpoints
    from archeus.cli.tui import screens as SC
    from v1.tui.test_acceptance import _StubApp

    def done(out, values):
        raise KeyError('runs')
    app = _StubApp({endpoints.sync(): {'client': {'scopes': ['approve']}}})
    act = SC.Act('A', 'Approve', 'approve', lambda k, v: {}, ident='approve:x', done=done,
                 sent='Sent.')
    with caplog.at_level(logging.ERROR):
        app.execute(act, {})
    records = [r for r in caplog.records if r.levelno >= logging.ERROR and r.exc_info]
    assert records and records[0].exc_info[0] is KeyError
