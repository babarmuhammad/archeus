"""T-1490: the uncovered branches of `archeus/cli/tui/screens.py` lines 706-734
(`verification_decision`) at tip c05dbf89. No source file is edited.

Ranked as the card asks (denial first, then boundaries, then error paths). Already covered by
tests/v1/unit/test_gaps_cli_tui_screens.py::test_verification_waits_only_for_a_human: the
accept post with a note, the human hint, the mission-evidence row when `mission_id` is set,
the broken verifier's hint with a reason, and no acts for the ERROR state.

1. 706-710 an exact AWAITING_HUMAN is the only state that offers commands: lower-case, a prefix,
   PASSED and RUNNING offer none and print no human hint.
2. 718-720 the reject action posts `decision: 'reject'` with the note and key, to the same
   `decide_verification(vid)` path as accept.
3. 712-714 a form without `note` sends '' for accept and for reject.
4. 710-721 ident `accept:<vid>` and `rejectv:<vid>`, and the two confirm texts, verbatim.
5. 706 and 708 the id is `item['ref']['id']`, never the item's own `id`; both paths use it.
6. 710-720 the reread list of both actions: attention, this verification, then missions, in order.
7. 724 the row's target is `open_('verification', vid)` for a human and a broken item alike.
8. 726-731 a broken verifier with no reason says 'no reason'.
9. 732-734 no `mission_id` means no 'Mission evidence' row and no mission target at all.
10. 715-716 the note field is optional on both actions, as one field each: ('note', ..., False).

Seams as in test_gaps_cli_tui_screens.py: a scripted core behind `app.core` that records posts,
an injected style and clock, `size` fixed. No process, socket, terminal or user config.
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
VID = 'v1'
HEAD = 'HEAD-ROW'


class _Core:
    def __init__(self):
        self.posts = []

    def get(self, path):
        return None, None

    def post(self, path, body):
        self.posts.append((path, copy.deepcopy(body)))
        return {}


def _app():
    core = _Core()
    app = A.App(core, Style(False, 'dark', False), size=lambda: (100, 40),
                clock=lambda: NOW_MS / 1000.0, stream=False)
    app.signal('stream_open')
    return app, core


def _item(state='AWAITING_HUMAN', **over):
    item = {'kind': 'verification', 'state': state, 'ref': {'kind': 'verification', 'id': VID},
            'since': NOW_ISO, 'reason': 'verifier crashed', 'mission_id': 'm1'}
    item.update(over)
    return item


def _doc(app, item):
    doc = SC.Doc(app, 100)
    SC.verification_decision(app, doc, item, HEAD)
    return doc


def _acts(doc):
    return list(doc.acts) + [a for ln in doc.lines for a in ln['acts']]


def _act(doc, key):
    got = [a for a in _acts(doc) if a['key'] == key]
    assert len(got) == 1, [a['key'] for a in _acts(doc)]
    return got[0]


def _said(doc):
    return '\n'.join(ln['text'] for ln in doc.lines)


def test_only_the_exact_awaiting_human_state_offers_commands_or_the_human_hint():
    app, _core = _app()
    for state in ('awaiting_human', 'AWAITING', 'PASSED', 'RUNNING'):
        doc = _doc(app, _item(state))
        assert _acts(doc) == [], state
        assert 'Nothing deterministic' not in _said(doc), state
    assert [a['key'] for a in _acts(_doc(app, _item()))] == ['A', 'R']


def test_reject_posts_reject_with_its_note_and_key_to_the_same_path():
    app, core = _app()
    _act(_doc(app, _item()), 'R')['run']('k2', {'note': 'wrong'})
    assert core.posts == [(endpoints.decide_verification(VID),
                           {'decision': 'reject', 'note': 'wrong', 'idempotency_key': 'k2'})]


def test_a_form_without_a_note_sends_an_empty_note_for_both_decisions():
    app, core = _app()
    doc = _doc(app, _item())
    _act(doc, 'A')['run']('ka', {})
    _act(doc, 'R')['run']('kr', {})
    assert [b['note'] for _p, b in core.posts] == ['', ''] and \
        [b['decision'] for _p, b in core.posts] == ['accept', 'reject']


def test_the_idents_and_confirm_texts_of_the_two_actions_are_fixed():
    app, _core = _app()
    doc = _doc(app, _item())
    a, r = _act(doc, 'A'), _act(doc, 'R')
    assert (a['ident'], r['ident']) == ('accept:' + VID, 'rejectv:' + VID)
    assert a['confirm'] == 'Accept this result as verified by you. It cannot be undone.'
    assert r['confirm'] == 'Reject this result. It cannot be undone.'
    assert (a['label'], r['label'], a['scope'], r['scope']) == (
        'Accept result', 'Reject result', 'approve', 'approve')


def test_the_id_comes_from_the_ref_and_both_actions_reread_in_order():
    app, core = _app()
    doc = _doc(app, _item(id='not-this-one'))
    want = [endpoints.attention_items(), endpoints.get_verification(VID),
            endpoints.list_missions()]
    assert _act(doc, 'A')['reread'] == want and _act(doc, 'R')['reread'] == want
    _act(doc, 'R')['run']('k', {})
    assert core.posts[0][0] == endpoints.decide_verification(VID)


def test_the_head_row_opens_the_verification_for_a_human_and_a_broken_item_alike():
    app, _core = _app()
    for item in (_item(), _item('ERROR')):
        doc = _doc(app, item)
        assert doc.lines[0]['text'] == HEAD
        assert doc.lines[0]['target'] == ('open', 'verification', VID, None)


def test_a_broken_verifier_with_no_reason_says_no_reason():
    app, _core = _app()
    doc = _doc(app, _item('ERROR', reason=None))
    assert 'The verifier broke (no reason)' in _said(doc)


def test_no_mission_id_means_no_mission_evidence_row_at_all():
    app, _core = _app()
    item = _item()
    del item['mission_id']
    doc = _doc(app, item)
    assert 'Mission evidence' not in _said(doc)
    assert not [ln for ln in doc.lines if ln['target'] and ln['target'][1] == 'mission']


def test_the_note_is_one_optional_field_on_both_actions():
    app, _core = _app()
    doc = _doc(app, _item())
    want = [('note', 'Note (optional)', False)]
    assert _act(doc, 'A')['fields'] == want and _act(doc, 'R')['fields'] == want
