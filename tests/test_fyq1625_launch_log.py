"""fyq1625 (triage T-9485 row 6): a failed session launch is logged before it is recorded.

The launch error is still returned and recorded on the session; the log now carries the
session id and the traceback too, so a crash in an adapter is not silent.
"""

import logging
from types import SimpleNamespace

from archeus.core.sessions import service as svc


class _Boom:
    id = 'h'

    def launch_argv(self, spec):
        raise RuntimeError('adapter exploded')


def test_a_failed_launch_is_logged_with_the_session_id(monkeypatch, caplog):
    s = SimpleNamespace(id='ses_9', launch_seq=1, harness_id='h', cwd='C:/x', project_id=None,
                        model=None, effort=None, permission_mode=None, last_request=None, provider_session_ref=None)
    sv = object.__new__(svc.SessionService)
    sv.adapters = {'h': _Boom()}
    sv.system = None
    sv._session = lambda sid: (s, 'home')
    sv._checked_cwd = lambda cwd, pid: None
    sv._do = lambda command, actor, **kw: {'won': True}
    caplog.set_level(logging.ERROR, logger='archeus.sessions')
    out = sv._launch('ses_9')
    assert out['launched'] is False and 'adapter exploded' in out['error']
    msgs = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert msgs and 'ses_9' in msgs[0].getMessage()
