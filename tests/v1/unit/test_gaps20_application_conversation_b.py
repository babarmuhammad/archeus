"""T-1648: gap probes for archeus/core/application/conversation.py's standing card, the
`remember` confirmation and the bare `why` origin sentences (850-949).

Probes not already pinned by name: the standing card's says text and based_on, the
confirmation reason and source the `remember` writes, and the two origin sentences the
existing bare-why test does not reach. The knowledge writes are monkeypatched; the
transaction and the mission rows are plain fakes, so no database, process or home
directory is involved.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import conversation as C
from archeus.core.application import knowledge as K
from archeus.core.domain import ids
from archeus.core.domain.values import Ref


class _Tx:
    def __init__(self, mission):
        self.mission = mission

    def get(self, kind, id_):
        if self.mission is not None and self.mission.id == id_:
            return SimpleNamespace(entity=self.mission)
        return None


def test_standing_card_says_never_use_and_sets_explicit_only(monkeypatch):
    monkeypatch.setattr(C, '_name', lambda tx, ref: 'account "Shared"')
    card = C._standing_card(None, {'kind': 'account', 'id': 'acc_1'})
    assert card['type'] == 'change' and card['scope'] == 'standing'
    assert card['ref'] == {'kind': 'account', 'id': 'acc_1'}
    assert card['says'] == ('Never use account "Shared" unless you name it: '
                            'its consumption becomes explicit_only.')
    assert card['command'] == {'name': 'setResourcePolicy', 'id': 'acc_1',
                               'body': {'consumption': 'explicit_only'}}
    assert card['based_on'] is None


def test_remember_confirms_the_explicit_preference_and_cites_the_message(monkeypatch):
    seen = {}

    def new_item(tx, **kw):
        seen['new'] = kw
        return SimpleNamespace(id='kn_1', title=kw['title'])

    def confirm(tx, **kw):
        seen['confirm'] = kw

    monkeypatch.setattr(K, 'new_item', new_item)
    monkeypatch.setattr(K, 'confirm', confirm)
    text = 'prefer tabs over spaces. ' * 12
    reply, kid = C._remember(None, 'actor_1', text, SimpleNamespace(id='msg_9'))
    assert seen['new']['type'] == 'PREFERENCE' and seen['new']['origin'] == 'explicit'
    assert seen['new']['source_kind'] == 'user'
    assert seen['new']['source_ref'] == Ref('message', 'msg_9')
    assert seen['new']['workspace_id'] == ids.GLOBAL_WORKSPACE
    assert seen['new']['title'] == text[:200]
    assert seen['confirm'] == {'actor': 'actor_1', 'knowledge_item_id': 'kn_1',
                               'reason': 'stated by you (remember)'}
    assert kid == 'kn_1'
    assert reply == 'Remembered: "%s" (kn_1).' % text[:200]


@pytest.mark.parametrize('origin,want', [
    ('automation', 'one of your automations started it'),
    ('legacy_import', 'it was brought over from the earlier app'),
])
def test_bare_why_gives_the_sentence_for_the_origins_not_yet_named(origin, want):
    m = SimpleNamespace(id='M1', title='Ship', objective='', origin=origin)
    got = C._why(_Tx(m), {'kind': 'mission', 'id': 'M1'}, bare=True)
    assert got == ('This mission exists because %s: "Ship".' % want, None)
