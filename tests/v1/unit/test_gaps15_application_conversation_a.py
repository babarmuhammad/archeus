"""T-1506: gap probes for archeus/core/application/conversation.py's date_meeting branches
that the dating tests do not reach, with every seam faked.

Probes already pinned by test_fix_conversation.py (an impossible date), test_pins_core_
application_conversation.py (a dated meeting, an already dated one, follow_mission moving
only the promoted idea) and test_gaps_core_application_conversation.py (choose's two
ValueErrors) are not repeated. follow_mission's KeyError for other states is unreachable:
missions/intent.py:82-83 passes only COMPLETED or CANCELLED.
"""

from types import SimpleNamespace

from archeus.core.application import conversation as C
from archeus.core.application import lifecycle


def _rig(monkeypatch, text, held_at=None):
    intents, replies, sets = [], [], []
    monkeypatch.setattr(C, '_user', lambda tx, message_id: SimpleNamespace(
        id=message_id, text=text))
    monkeypatch.setattr(lifecycle, 'load', lambda tx, kind, id_: SimpleNamespace(
        entity=SimpleNamespace(id=id_, name='Weekly', held_at=held_at)))
    monkeypatch.setattr(C, '_intent', lambda tx, actor, msg, **fields: (
        intents.append(fields) or SimpleNamespace(id='I1')))
    monkeypatch.setattr(C, '_set', lambda tx, actor, it, **fields: (
        sets.append(fields) or it))
    monkeypatch.setattr(C, '_reply', lambda tx, actor, msg, it, text, **kw: (
        replies.append(text) or text))
    tx = SimpleNamespace(update=lambda *a, **k: sets.append(('update', a, k)))
    return tx, intents, sets, replies


def test_a_reply_with_no_date_is_declined_with_the_example_reason(monkeypatch):
    """conversation.py:617-621: a reply with no ISO date declines with the stated example,
    and no meeting update is written."""
    tx, _, sets, replies = _rig(monkeypatch, 'it was on a Tuesday')
    out = C.Conversations.date_meeting(None, tx, actor='a', message_id='m1', meeting_id='M1')
    assert out == 'I did not date "Weekly": I found no date like 2026-09-20 in your reply.'
    assert replies == [out]
    assert {'resolution': 'declined'} in sets
    assert not any(isinstance(s, tuple) and s[0] == 'update' for s in sets)


def test_the_dating_intent_is_recorded_as_a_grammar_control_verb_on_the_meeting(monkeypatch):
    """conversation.py:609-610: before the date is read, the intent is recorded as a
    control_verb from the grammar, targeting the meeting, with reason 'held_at'."""
    tx, intents, _, _ = _rig(monkeypatch, 'no date here')
    C.Conversations.date_meeting(None, tx, actor='a', message_id='m1', meeting_id='M1')
    assert intents == [{'kind': 'control_verb', 'via': 'grammar',
                        'target_refs': ({'kind': 'meeting', 'id': 'M1'},),
                        'reason': 'held_at'}]
