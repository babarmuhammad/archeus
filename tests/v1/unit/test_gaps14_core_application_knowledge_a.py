"""T-1480: the branches of `archeus/core/application/knowledge.py` confirm, reject,
retract and supersede that the DB-backed gap tests leave open. The seams are
recording stubs over `lifecycle.load`, `lifecycle.fire`, `new_item`, `relate` and
`view`: no database, no clock, no subprocess. The tx carries a fixed `now`."""

from types import SimpleNamespace

import pytest

from archeus.core.application import knowledge as K
from archeus.core.application import lifecycle
from archeus.core.domain.values import Ref

NOW = '2026-11-14T10:00:00Z'
ACTOR = 'actor-1'


class Rig:
    _TO = {'confirm': 'CONFIRMED', 'superseded': 'SUPERSEDED',
           'reject': 'REJECTED', 'retract': 'RETRACTED'}

    def __init__(self, monkeypatch):
        self.rows, self.fires, self.news, self.relates = {}, [], [], []
        self.seq = 0
        self.tx = SimpleNamespace(now=NOW, where=lambda *a, **k: [])
        monkeypatch.setattr(lifecycle, 'load', self.load)
        monkeypatch.setattr(lifecycle, 'fire', self.fire)
        monkeypatch.setattr(K, 'new_item', self.new_item)
        monkeypatch.setattr(K, 'relate', self.relate)
        monkeypatch.setattr(K, 'view', lambda row: row.id)

    def add(self, id_, state, supersedes_id=None, **kw):
        kw.setdefault('type', 'PREFERENCE')   # a real item always has a type; not a constraint
        self.rows[id_] = SimpleNamespace(id=id_, state=state, supersedes_id=supersedes_id, **kw)

    def load(self, tx, cls, entity_id):
        if entity_id not in self.rows:
            raise lifecycle.NotFound(entity_id)
        return SimpleNamespace(id=entity_id, entity=self.rows[entity_id])

    def fire(self, tx, cls, entity_id, trigger, **kw):
        self.seq += 1
        self.fires.append((entity_id, trigger, kw))
        self.rows[entity_id].state = self._TO[trigger]
        return SimpleNamespace(id=entity_id), SimpleNamespace(seq=self.seq)

    def new_item(self, tx, *, actor, **fields):
        new = SimpleNamespace(id='kn_new', state='CANDIDATE', **fields)
        self.rows[new.id] = new
        self.news.append(fields)
        return new

    def relate(self, tx, *, actor, **kw):
        self.relates.append(kw)
        return 'rel_1', True


@pytest.fixture
def rig(monkeypatch):
    return Rig(monkeypatch)


def test_confirm_with_no_predecessor_fires_once_and_supersedes_nothing(rig):
    rig.add('kn_a', 'CANDIDATE')
    out = K.confirm(rig.tx, actor=ACTOR, knowledge_item_id='kn_a')
    assert [(i, t) for i, t, _ in rig.fires] == [('kn_a', 'confirm')]
    assert rig.fires[0][2]['reason'] == 'confirmed by the user'
    assert out == {'knowledge_item': 'kn_a', 'changed': True, 'superseded': None,
                   'replaced': None, 'seq': 1}


def test_confirm_of_a_replacement_for_a_confirmed_item_seq_is_the_last_moved_event(rig):
    rig.add('kn_old', 'CONFIRMED')
    rig.add('kn_new', 'CANDIDATE', supersedes_id='kn_old')
    out = K.confirm(rig.tx, actor=ACTOR, knowledge_item_id='kn_new')
    assert [(i, t) for i, t, _ in rig.fires] == [('kn_new', 'confirm'), ('kn_old', 'superseded')]
    assert rig.fires[1][2]['fields'] == {'valid_until': NOW, 'superseded_by_id': 'kn_new'}
    assert (out['superseded'], out['replaced'], out['seq']) == ('kn_old', None, 2)


@pytest.mark.parametrize('fn, trigger', [(K.reject, 'reject'), (K.retract, 'retract')])
def test_reject_and_retract_pass_the_version_through_and_report_their_event(rig, fn, trigger):
    rig.add('kn_a', 'CONFIRMED')
    out = fn(rig.tx, actor=ACTOR, knowledge_item_id='kn_a', reason='why', expected_version=7)
    assert rig.fires == [('kn_a', trigger, {'actor': ACTOR, 'reason': 'why',
                                            'expected_version': 7})]
    assert out == {'knowledge_item': 'kn_a', 'changed': True, 'seq': 1}


def _confirmed_old(rig):
    rig.add('kn_old', 'CONFIRMED', type='PREFERENCE', title='Old', text='t',
            project_id='prj_1', workspace_id='ws_1', anchors=('a',))


def test_supersede_asks_for_an_explicit_user_item_of_the_same_scope_type_and_anchors(rig):
    _confirmed_old(rig)
    K.supersede(rig.tx, actor=ACTOR, knowledge_item_id='kn_old', title='New', text='n')
    assert rig.news == [{
        'workspace_id': 'ws_1', 'project_id': 'prj_1', 'type': 'PREFERENCE',
        'title': 'New', 'text': 'n', 'origin': 'explicit', 'supersedes_id': 'kn_old',
        'source_kind': 'user', 'source_ref': Ref('knowledge_item', 'kn_old'),
        'anchors': ('a',)}]


def test_supersede_links_the_new_item_to_the_old_one_as_an_extracted_user_relation(rig):
    _confirmed_old(rig)
    K.supersede(rig.tx, actor=ACTOR, knowledge_item_id='kn_old', title='New')
    assert rig.relates == [{
        'src': ('knowledge_item', 'kn_new'), 'rel': 'supersedes',
        'dst': ('knowledge_item', 'kn_old'), 'tier': 'EXTRACTED',
        'project_id': 'prj_1', 'source_kind': 'user'}]


def test_confirm_whose_predecessor_does_not_resolve_raises_before_any_fire(rig):
    rig.add('kn_new', 'CANDIDATE', supersedes_id='kn_ghost')
    with pytest.raises(lifecycle.NotFound):
        K.confirm(rig.tx, actor=ACTOR, knowledge_item_id='kn_new')
    assert rig.fires == []
