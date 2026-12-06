"""fyq734 (T-9417): the reads behind the writer's knowledge, idea and attention
paths name their scope in SQL instead of decoding whole tables."""

from archeus.core.application import attention, commands, knowledge
from archeus.core.application.conversation import Conversations
from archeus.core.domain import entities
from archeus.infra.db import rows
from v1.conftest import archeus_home                       # noqa: F401 (fixture)
from v1.integration.conftest import db                     # noqa: F401 (fixture)
from v1.integration.test_policy import Rig


class RecordingTx:
    def __init__(self):
        self.eqs = []

    def where(self, cls, **eq):
        self.eqs.append(eq)
        return []


def test_the_duplicate_check_asks_the_store_for_its_scope():
    tx = RecordingTx()
    assert knowledge._live(tx, type_='decision', project_id='project_1',
                           workspace_id='workspace_1', k='x') is None
    assert tx.eqs == [{'type': 'decision', 'workspace_id': 'workspace_1',
                       'project_id': 'project_1'}]


def test_the_duplicate_check_without_a_project_leaves_project_out_of_sql():
    tx = RecordingTx()
    knowledge._live(tx, type_='decision', project_id=None, workspace_id='workspace_1', k='x')
    assert tx.eqs == [{'type': 'decision', 'workspace_id': 'workspace_1'}]


def test_follow_mission_asks_only_for_implementing_ideas():
    tx = RecordingTx()
    out = Conversations.follow_mission(None, tx, actor=None, mission_id='mission_1',
                                       to='COMPLETED')
    assert out == {'ideas': []}
    assert tx.eqs == [{'state': 'IMPLEMENTING'}]


def test_attention_decodes_no_terminal_mission(db, monkeypatch):
    r = Rig(db)
    for _ in range(5):
        mid = r.do(commands.create_mission, who=r.user, title='c', objective='o')['id']
        r.do(r.missions.cancel, mission_id=mid)
    seen, real = [], rows.decode

    def counting(cls, record):
        if cls is entities.Mission:
            seen.append(record['id'])
        return real(cls, record)

    monkeypatch.setattr(rows, 'decode', counting)
    with db.read() as conn:
        assert attention.attention(conn)['items'] == []
    assert seen == []
