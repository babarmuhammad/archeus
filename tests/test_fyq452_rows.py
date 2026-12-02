"""fyq452: a crash in the engine loop while Core is stopping is logged, not dropped."""
import logging

from archeus.core import runtime


class _Engine:
    def reconcile_orphans(self):
        raise RuntimeError('reconcile blew up')


class _DB:
    writer = None


def test_engine_crash_while_stopping_is_logged(caplog):
    loop = runtime.EngineLoop(_Engine(), _DB())
    loop._stop.set()
    with caplog.at_level(logging.ERROR):
        loop._run()
    assert loop.state == 'stopped'
    errors = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert errors, 'a crash during stop must leave a log record'
    assert errors[0].exc_info and 'reconcile blew up' in str(errors[0].exc_info[1])
