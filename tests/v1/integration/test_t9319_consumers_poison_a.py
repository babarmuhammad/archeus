"""T-3246 — consumers.deliver quarantined nothing: one row whose stored payload will
not decode was re-hit on every pass, so that consumer's cursor never moved, every
event behind it went undelivered, and retention was clamped behind it too.

Source slice under test: archeus/infra/eventlog/consumers.py:53-89 — the poison
handling inside `deliver`: the `except ValueError as err:` arm of the decode loop
and the `if poison is not None: raise poison` tail.

Probes (the middle event is poisoned through the writer: its stored payload is set
to `null`, which decodes to a non-dict, so `outbox.decode` raises its documented
`ValueError`):

1. test_the_pass_that_meets_a_poison_row_still_fails_loudly_once — the pass that
   meets the poison row still raises `ValueError` and the handler saw exactly the
   readable prefix [seq1]. The pin that stops the fix from swallowing the poison.
2. test_a_later_pass_gets_behind_the_poison_row — RED today: after the raising
   pass, a second `deliver` returns without raising, delivers [seq3], leaves
   `consumers.cursor` at seq3, and `consumer_effects` holds a quarantine row for
   seq2 whose result starts with 'undecodable'.
3. test_the_poison_is_quarantined_once_and_neighbours_keep_normal_effects — green
   control: ordinary effect rows for seq1/seq3, exactly one quarantine row for
   seq2, and a third `deliver` returns 0.
4. test_no_poison_no_behaviour_change — green control: a clean consumer delivers
   all three, returns the count, advances to head (mirrors test_eventlog.py's
   once-in-order test so the card cannot pass by skipping the bookkeeping).
"""

import pytest

from archeus.infra.eventlog import consumers


def _poison(tx, *, seq):
    tx.execute("UPDATE events SET payload = 'null' WHERE seq = ?", (seq,))


def _cursor(db, name):
    with db.read() as r:
        return consumers.cursor(r, name)


def _effects(db, name):
    with db.read() as r:
        rows = r.execute(
            'SELECT event_seq, result FROM consumer_effects WHERE consumer = ? '
            'ORDER BY event_seq', (name,)).fetchall()
    return [tuple(x) for x in rows]


def _three_with_poisoned_middle(db, new_mission):
    s1 = new_mission('a')['seq']
    s2 = new_mission('b')['seq']
    s3 = new_mission('c')['seq']
    db.writer.execute(_poison, {'seq': s2})               # corrupt only this test's own row
    return s1, s2, s3


def test_the_pass_that_meets_a_poison_row_still_fails_loudly_once(db, new_mission):
    s1, _, _ = _three_with_poisoned_middle(db, new_mission)
    calls = []
    with pytest.raises(ValueError):
        consumers.deliver(db, 't9319-raise-once', lambda e: calls.append(e.seq) or 'done')
    assert calls == [s1]                                  # the raise must survive the fix


def test_a_later_pass_gets_behind_the_poison_row(db, new_mission):
    s1, s2, s3 = _three_with_poisoned_middle(db, new_mission)
    name = 't9319-behind'
    calls = []
    with pytest.raises(ValueError):
        consumers.deliver(db, name, lambda e: calls.append(e.seq) or 'done')
    assert calls == [s1]
    # the pass behind the poison row must move the log instead of re-hitting it
    assert consumers.deliver(db, name, lambda e: calls.append(e.seq) or 'done') == 1
    assert calls == [s1, s3]
    assert _cursor(db, name) == s3
    assert any(seq == s2 and result.startswith('undecodable')
               for seq, result in _effects(db, name))


def test_the_poison_is_quarantined_once_and_neighbours_keep_normal_effects(db, new_mission):
    s1, s2, s3 = _three_with_poisoned_middle(db, new_mission)
    name = 't9319-effects'
    calls = []
    with pytest.raises(ValueError):
        consumers.deliver(db, name, lambda e: calls.append(e.seq) or 'done')
    assert consumers.deliver(db, name, lambda e: calls.append(e.seq) or 'done') == 1
    assert consumers.deliver(db, name, lambda e: calls.append(e.seq) or 'done') == 0
    assert calls == [s1, s3]                              # the poison never reached a handler
    rows = _effects(db, name)
    assert [(seq, res) for seq, res in rows if seq != s2] == [(s1, 'done'), (s3, 'done')]
    quarantine = [res for seq, res in rows if seq == s2]  # one row, not a re-hit each pass
    assert len(quarantine) == 1 and quarantine[0].startswith('undecodable')
    assert _cursor(db, name) == s3


def test_no_poison_no_behaviour_change(db, new_mission):
    made = [new_mission()['seq'] for _ in range(3)]
    calls = []
    assert consumers.deliver(db, 't9319-clean',
                             lambda e: calls.append(e.seq) or 'done') == 3
    assert calls == made and _cursor(db, 't9319-clean') == made[-1]
