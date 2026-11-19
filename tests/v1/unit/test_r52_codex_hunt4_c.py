"""R52 codex hunt 4, probe for archeus/core/sessions/service.py _launch: a second
launch with a new brief keeps the first delivery copy, so the opening line sends
the agent to a stale brief while the application cursor has already moved on.

Fakes only: tmp_path as the working directory, fake adapter, fake node, fake
artifact store. No process, no network.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import sessions as S
from archeus.core.sessions import service as SV


class _Node:
    def open_terminal(self, argv, cwd=None, env=None, title=None):
        return object(), None


class _Adapter:
    def launch_argv(self, spec):
        return SimpleNamespace(argv=['agent'], env={}, ref='ref-1')


@pytest.mark.xfail(strict=True, reason='_launch writes the delivery copy only when the file is '
                   'absent, so a second brief for the same session is never delivered')
def test_a_second_brief_replaces_the_delivered_copy(tmp_path, monkeypatch):
    blobs = {'sha-1': b'FIRST BRIEF', 'sha-2': b'SECOND BRIEF: what changed since'}
    monkeypatch.setattr(SV, 'artifacts', SimpleNamespace(get=lambda sha: blobs[sha]))
    def do(command, actor, key=None, **kw):
        if command is S.claim_launch:
            return {'won': True}
        return {}
    svc = object.__new__(SV.SessionService)
    svc.system = 'system'
    svc.node = _Node()
    svc.adapters = {'fake': _Adapter()}
    svc._do = do
    session = SimpleNamespace(id='ses_1', cwd=str(tmp_path), harness_id='fake', mode='user',
                              model='m', effort='e', provider_session_ref=None,
                              last_request=None, launch_seq=1)
    svc._session = lambda sid: (session, str(tmp_path))

    svc._launch('ses_1', 'sha-1', 'the brief')
    session.launch_seq = 2
    svc._launch('ses_1', 'sha-2', 'the brief of what changed')

    with open(SV.delivery_path(str(tmp_path), 'ses_1'), 'rb') as f:
        assert f.read() == b'SECOND BRIEF: what changed since'
