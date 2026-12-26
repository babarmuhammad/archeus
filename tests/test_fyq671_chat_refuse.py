import copy
import datetime

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import screens as SC
from archeus.cli.tui.view import Style

NOW_MS = int(datetime.datetime(2026, 10, 30, 12, 0,
                               tzinfo=datetime.timezone.utc).timestamp() * 1000)


class FakeCore:
    def __init__(self, answers):
        self.answers = answers

    def get(self, path):
        if path in self.answers:
            return copy.deepcopy(self.answers[path]), 5
        return None, None

    def post(self, path, body):
        return {}


def stale_plan_approval(refuse_eligible):
    return {'id': 'ap1', 'kind': 'plan', 'state': 'PENDING', 'eligible': False,
            'eligible_why': 'stale', 'refuse_eligible': refuse_eligible,
            'eligible_detail': None, 'step_up': False, 'conversation_id': 'c1',
            'presented': {'scope': 'deploy v2', 'why': 'it touches prod',
                          'consequences': {'approve': 'it runs', 'reject': 'it does not'},
                          'what': [], 'against': {}, 'reusable': None},
            'action_hash': 'f' * 32, 'version': 4, 'expires_at': '2026-10-30T13:00:00Z',
            'decided_by': None, 'decided_at': None}


def sync_view():
    return {'client': {'id': 'dev-me', 'name': 'Terminal', 'origin': 'local',
                       'principal_id': 'p1', 'scopes': ['observe', 'control', 'approve', 'admin'],
                       'capabilities': {'step_up': 'none'}},
            'core': {'instance': 'core-1'}, 'floor_seq': 0, 'head_seq': 5}


def chat_acts(refuse_eligible):
    answers = {endpoints.get_approval('ap1'): stale_plan_approval(refuse_eligible),
               endpoints.sync(): sync_view()}
    app = A.App(FakeCore(answers), Style(False, 'dark', False), size=lambda: (100, 40),
                clock=lambda: NOW_MS / 1000.0, stream=False)
    app.signal('stream_open')
    doc = SC.Doc(app, 100)
    SC.chat_approval(app, doc, 'ap1', 'ident', 'c1')
    acts = list(doc.acts) + [a for ln in doc.lines for a in ln['acts']]
    return {a['key']: a for a in acts}


def test_a_stale_plan_approval_Core_will_refuse_can_be_rejected_in_the_chat_card():
    acts = chat_acts(refuse_eligible=True)
    assert acts['R']['disabled'] is None
    assert acts['A']['disabled'] == 'Not decidable now: stale.'
