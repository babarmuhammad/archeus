"""FYQ-295: four stored or returned texts that carried raw secrets or home paths. Each test
fakes the seam it needs and checks the text that would be stored or returned. Every
value is synthetic; a home is a tmp_path, never a real account home."""

from types import SimpleNamespace

from archeus.core.application import lifecycle, sessions
from archeus.core.domain import entities
from archeus.core.homes import Homes
from archeus.core.world import status
from archeus.core.world import worker as world_worker
from archeus.core.world.worker import World
from archeus.harnesses import base, calls
from archeus.infra.db import rows

S = 'SYNTHsecret9'


class _Db:
    pass


def test_a_launch_error_is_stored_redacted(monkeypatch):
    stored = {}

    class _Tx:
        def update(self, entity, sid, got, actor):
            stored.update(got)
    monkeypatch.setattr(sessions, '_core', lambda actor: None)
    monkeypatch.setattr(sessions, '_event', lambda *a, **k: None)
    monkeypatch.setattr(sessions, '_live_homes', lambda tx: Homes())
    sess = SimpleNamespace(id='S1', launch_seq=1, launched_seq=0, provider_session_ref=None,
                           to_dict=lambda: {'id': 'S1'})
    monkeypatch.setattr(lifecycle, 'load', lambda tx, cls, sid: SimpleNamespace(entity=sess))
    sessions.launched(_Tx(), actor=SimpleNamespace(kind='system'), session_id='S1',
                      launch_seq=1, error='OSError: password=' + S)
    assert S not in stored['launch_error']
    assert stored['launch_error'].startswith('OSError: ')


def test_a_knowledge_pass_reason_is_redacted_without_homes(monkeypatch):
    route = SimpleNamespace(source=SimpleNamespace(kind='repository_inspection'),
                            outcome={'state': 'failed', 'reason': 'password=' + S}, id='D1')

    def where(conn, cls, **kw):
        return [SimpleNamespace(entity=route)] if cls is entities.RouteDecision else []
    monkeypatch.setattr(rows, 'where', where)
    got = status.knowledge_pass(None, 'pj')
    assert S not in got['reason']


def test_a_failed_claude_login_detail_names_no_home(tmp_path):
    home = str(tmp_path / 'claude-home')
    st = calls.ClaudeCodeCaller().authenticate(base.AccountRef('claude-code', home))
    assert not st.ok and home not in st.detail


def test_a_failed_pi_home_detail_names_no_home(tmp_path):
    home = str(tmp_path / 'pi-home')
    st = calls.PiCaller().authenticate(base.AccountRef('pi', home))
    assert not st.ok and home not in st.detail


def test_an_extractor_error_is_stored_redacted(monkeypatch):
    failures = []

    def run(command, **kw):
        if command is world_worker.world.fail_inspection:
            failures.append(kw['failure'])
        return {'inspection_id': 'I1'} if command is world_worker.world.begin_inspection else {}

    def boom(path):
        raise RuntimeError('password=' + S)
    w = World(_Db(), actor='actor-1')
    w._run = run
    monkeypatch.setattr(world_worker.inspection, 'inspect', boom)
    w._inspect(SimpleNamespace(id='R1', path='/r', project_id='pj'), 'H', None, None)
    assert failures and S not in failures[0]
