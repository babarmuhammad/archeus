"""The mission screen cancels a mission: it asks Core in the mission's own thread, and the
card there (which says a cancelled mission does not come back) confirms it."""
import time

import pytest

from archeus.cli._api import endpoints

from .conftest import app_on, settled, state
from .conftest import mission as new_mission
from .conftest import deploy  # noqa: F401 (fixture)
from v1.conftest import archeus_home  # noqa: F401 (fixture)
from .test_acceptance import _StubApp

MID = 'msn_1'


def _app(mstate, cards=()):
    app = _StubApp({
        endpoints.get_mission(MID): {'id': MID, 'title': 'Ship', 'state': mstate,
                                     'objective': 'o', 'version': 2},
        endpoints.get_mission_plan(MID): {'versions': [], 'plan': None},
        endpoints.list_messages(MID): {'messages': [
            {'id': 'msg_1', 'author': 'archeus', 'text': 't', 'cards': list(cards)}]},
        endpoints.attention_items(): {'items': [], 'count': 0}, endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'scopes': ['observe', 'control'],
                                      'capabilities': {'step_up': 'local'}}}})
    app.open('mission', MID, 'outcome')
    app.frame()
    return app


def _ask(app):
    return [a for a in app._doc.acts if a['label'] == 'Cancel mission…']


@pytest.mark.parametrize('mstate', ['CREATED', 'PLANNING', 'APPROVAL_REQUIRED', 'BLOCKED',
                                    'PAUSED', 'FAILED'])
def test_it_is_offered_where_core_allows_it(mstate):
    app = _app(mstate)
    act, = _ask(app)
    sent = []
    app.core.post = lambda path, body: sent.append((path, body)) or {}
    app.execute(act, {})
    assert sent[0][0] == endpoints.post_message(MID) and sent[0][1]['text'] == '/cancel'
    assert app.route['tab'] == 'now'            # where the card that confirms it appears


@pytest.mark.parametrize('mstate', ['EXECUTING', 'VERIFYING', 'REVIEWING', 'COMPLETED',
                                    'CANCELLED'])
def test_it_is_not_offered_where_core_refuses(mstate):
    assert not _ask(_app(mstate))


def test_a_mission_waiting_for_approval_is_cancelled_from_its_screen(deploy):  # noqa: F811
    mid = new_mission(deploy)
    settled(deploy, mid, 'APPROVAL_REQUIRED')
    app = app_on(deploy)
    app.open('mission', mid, 'outcome')
    app.frame()
    app.execute(_ask(app)[0], {})
    deadline = time.monotonic() + 20
    while True:
        app.cache.clear()
        app.frame()
        cards = [a for x in app._doc.lines for a in x['acts'] if a['label'] == 'Cancel mission']
        if cards:
            break
        assert time.monotonic() < deadline, 'no cancel card'
        time.sleep(0.2)
    assert cards[0]['disabled'] is None and 'does not come back' in cards[0]['confirm']
    app.execute(cards[0], {})
    assert state(deploy, mid) == 'CANCELLED'
