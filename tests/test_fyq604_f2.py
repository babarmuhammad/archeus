"""FYQ-604 (2418.F2): a stop that refuses an in-flight own call must hold the event.

Core.stop closes isolation admission before the workers are joined. An own call whose
spawn is refused then raises IsolationClosed. OwnCalls used to turn that into a failed
call, the knowledge handler recorded it as the event's effect and the cursor moved on, so
the knowledge work was lost. It must propagate, and the event must come round again.
"""

import os
import tempfile
from types import SimpleNamespace

_HOME = tempfile.mkdtemp(prefix='fyq604-home-')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

import pytest  # noqa: E402

from archeus.core import calls as OC  # noqa: E402
from archeus.core import ports  # noqa: E402
from archeus.core.application import calls as C  # noqa: E402
from archeus.core.application import commands  # noqa: E402
from archeus.core.domain import entities  # noqa: E402
from archeus.core.domain.values import Ref  # noqa: E402
from archeus.core.knowledge import worker  # noqa: E402
from archeus.harnesses.fake import FakeCaller  # noqa: E402
from archeus.infra.db import Database, rows  # noqa: E402
from archeus.infra.eventlog import consumers  # noqa: E402
from archeus.node.isolation import IsolationClosed  # noqa: E402


@pytest.fixture
def db(tmp_path, monkeypatch):
    # the module-level home belongs to whichever test module was imported last
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    d = Database.open()
    yield d
    d.close()


class Refused(FakeCaller):
    def call(self, spec):
        raise IsolationClosed()


def _actors(db):
    def reg(kind, scopes):
        return Ref(kind, db.writer.execute(commands.register_principal, {
            'kind': kind, 'scopes': scopes})['id'])
    return reg('system', ('system',)), reg('user_device', ('observe', 'control', 'approve',
                                                            'admin'))


def _ask(own):
    return own.run(purpose='knowledge_extraction', workspace_id='ws_global',
                   source={'kind': 'mission', 'id': 'msn_x'}, project_id=None, prompt='p',
                   schema=None, check=lambda p: [], workdir='.')


def test_a_call_refused_by_a_stop_propagates_and_leaves_its_route_open(db):
    system, user = _actors(db)
    db.writer.execute(C.decide_provider_terms, {'actor': user, 'harness_id': 'pi',
                                                'headless': 'permitted'})
    own = OC.OwnCalls(db, actor=system, callers=[Refused('pi')],
                      preference=ports.FixedOwnCallPreference(harness='pi'))
    with pytest.raises(IsolationClosed):
        _ask(own)
    with db.read() as c:
        (rd,) = [r.entity for r in rows.where(c, entities.RouteDecision)]
    assert rd.outcome is None          # no failure recorded: the restart sweep ends it


def test_a_knowledge_event_refused_by_a_stop_is_held_not_recorded():
    k = object.__new__(worker.Knowledge)

    def refused(e):
        raise IsolationClosed()

    k._dispatch = refused
    with pytest.raises(consumers.Hold):
        k._handle(SimpleNamespace(seq=7, type='meeting.imported', payload={}))
