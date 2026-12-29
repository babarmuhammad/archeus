"""fyq565: the TUI approval card refuses on refuse_eligible, approves on eligible.

An expired pending approval is closed to Approve (eligible False) but Core still
takes Reject and Request changes (refuse_eligible True, p9-design-gate 8.5 and
29.3). Reject and Request changes must stay enabled; Approve keeps Core's reason.
"""

import copy
import datetime

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import screens as SC
from archeus.cli.tui.view import Style

NOW_ISO = '2026-10-30T12:00:00Z'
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


def make_app(answers):
    app = A.App(FakeCore(answers), Style(False, 'dark', False), size=lambda: (100, 40),
                clock=lambda: NOW_MS / 1000.0, stream=False)
    app.signal('stream_open')
    return app


def render(app, fn, *args):
    doc = SC.Doc(app, 100)
    fn(app, doc, *args)
    return doc


def all_acts(doc):
    return list(doc.acts) + [a for ln in doc.lines for a in ln['acts']]


def act(doc, key):
    got = [a for a in all_acts(doc) if a['key'] == key]
    assert len(got) == 1, 'expected exactly one act %r' % key
    return got[0]


def expired_approval(refuse_eligible):
    return {'id': 'ap1', 'kind': 'plan', 'state': 'PENDING', 'eligible': False,
            'eligible_why': 'expired', 'refuse_eligible': refuse_eligible,
            'eligible_detail': None, 'step_up': False,
            'presented': {'scope': 'deploy v2', 'why': 'it touches prod',
                          'consequences': {'approve': 'it runs', 'reject': 'it does not'},
                          'what': [], 'against': {}, 'reusable': None},
            'action_hash': 'f' * 32, 'version': 4, 'expires_at': '2026-10-30T11:00:00Z',
            'decided_by': None, 'decided_at': None}


def sync_view():
    return {'client': {'id': 'dev-me', 'name': 'Terminal', 'origin': 'local',
                       'principal_id': 'p1', 'scopes': ['observe', 'control', 'approve', 'admin'],
                       'capabilities': {'step_up': 'none'}},
            'core': {'instance': 'core-1'}, 'floor_seq': 0, 'head_seq': 5}


def card(refuse_eligible):
    app = make_app({endpoints.get_approval('ap1'): expired_approval(refuse_eligible),
                    endpoints.sync(): sync_view()})
    return render(app, SC.approval_card, 'ap1')


def test_an_expired_approval_can_still_be_refused():
    doc = card(refuse_eligible=True)
    assert act(doc, 'R')['disabled'] is None
    assert act(doc, 'C')['disabled'] is None
    assert act(doc, 'A')['disabled'] == 'Not decidable now: expired.'


def test_an_approval_Core_will_not_refuse_is_disabled_for_refusing_too():
    doc = card(refuse_eligible=False)
    assert act(doc, 'R')['disabled'] == 'Not decidable now: expired.'
    assert act(doc, 'C')['disabled'] == 'Not decidable now.'


def test_both_cards_show_the_whole_command_of_an_action():
    # fyq1738: an approval names more than its class; a long command wraps, it is never cut
    a = dict(expired_approval(True), kind='action')
    a['presented'] = dict(a['presented'], what=[
        {'task': 't1', 'class': 'git_push', 'target': 'git push', 'decision': 'ASK',
         'command': 'Bash: git push origin %s end' % ('x' * 200), 'branch': 'main'}])
    app = make_app({endpoints.get_approval('ap1'): a, endpoints.sync(): sync_view()})
    for doc in (render(app, SC.approval_card, 'ap1'),
                render(app, SC.chat_approval, 'ap1', 'i', 'c1')):
        text = ''.join(ln['text'].strip() for ln in doc.lines)
        assert 'Command: Bash: git push origin' in text and 'x' * 200 in text.replace(' ', '')
        assert 'end' in text and 'Branch: main' in text
        assert max(len(ln['text']) for ln in doc.lines if 'x' * 40 in ln['text']) <= 100
