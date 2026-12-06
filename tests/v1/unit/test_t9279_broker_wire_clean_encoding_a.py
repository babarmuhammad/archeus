"""T-3201 (pin only — no production change): `wire.clean` blesses header text the
broker's own writer cannot encode.

Slice: `archeus/node/broker_bridge.py:88-90` — `clean()` at :91-93 on this tree —
admits a value with `not CTL.search(text.encode('latin-1', 'replace'))` (`CTL` pinned
at broker_bridge.py:46, :49 on this tree, as `re.compile(rb'[\\x00-\\x08\\x0a-\\x1f\\x7f]')`).
Consumers: the filter is consulted at `archeus/node/broker.py:574` (the reason phrase;
:631 on this tree) and `archeus/node/broker.py:580` (every relayed header line; :637
on this tree). Writers: the head is then published with a STRICT encode at
`archeus/node/broker.py:604` (`.encode('latin-1') + body`; :661 on this tree) and
`archeus/node/broker.py:607` (:664 on this tree), and `broker_bridge.frame`
(broker_bridge.py:183-189) encodes the request side the same strict way.

Defect in one line: the filter's `'replace'` error handler blesses text the strict
writer rejects — U+20AC becomes b'?' for `CTL`, so `clean` answers True, while the
exact `.encode('latin-1')` the shipped writer runs over that value raises
`UnicodeEncodeError`. The suite already half-pins this at
tests/v1/unit/test_gaps21_broker_bridge_a.py:21-23, which lists `'café'` and `'€'`
as clean.

No fix is applied here. The two coherent resolutions — make the filter match the
writer, or widen the writer's codec (a protocol decision about an HTTP head) — are
the Owner's to choose, not the implementer's.
"""

import pytest

from archeus.node import broker_bridge as wire

# every control character in this file is written with chr(); none appears raw.
# the three classes the probe must mix: plain ASCII, latin-1-representable, and
# not-representable-but-currently-clean (the euro sign the suite already calls clean).
HEAD_SAMPLES = (
    'X-Total-Count: 12',          # plain ASCII
    'X-Title: café',              # latin-1-representable
    'X-Title: Über',              # latin-1-representable
    'X-Title: \u20ac',            # euro: clean today, unencodable by the strict writer
    'X-Title: \u2014',            # em dash: same class
    'X-Title: \u4e2d\u6587',      # CJK: same class
)


@pytest.mark.xfail(
    strict=True,
    raises=UnicodeEncodeError,
    reason='defect: broker_bridge.py:88-90 filters with errors=replace while broker.py:604 '
           'encodes the head strictly, so a value above U+00FF is clean and unencodable',
)
def test_everything_the_filter_blesses_the_writer_can_encode():
    """The pinned defect: everything `clean` admits must survive the writer's encode.

    Today the euro and em-dash (and CJK) samples satisfy `wire.clean` and raise
    `UnicodeEncodeError` at the strict encode — that raise is the xfail. Whichever
    coherent fix lands, this probe passes and `strict=True` turns the XPASS into a
    loud signal to promote the file.
    """
    for t in HEAD_SAMPLES:
        if wire.clean(t):
            try:
                t.encode('latin-1')
            except UnicodeEncodeError as exc:
                # re-raised as the same exception type so `raises=` holds, with the
                # failing value named in the message (the card's assertion message)
                raise UnicodeEncodeError(
                    exc.encoding, t, exc.start, exc.end,
                    'broker_bridge.py:88-90 (clean, :91-93 on this tree) blesses %r '
                    'but the strict writer of broker.py:604 (:661 on this tree) cannot '
                    'encode it' % (t,)) from exc


def test_the_two_sides_disagree_inside_shipped_code():
    """The repro at unit level, no socket and no thread: filter and writer disagree.

    `wire.clean` answers True for the exact value the relay loop admits, and the
    exact expression the shipped writer executes over it raises.
    """
    value = 'X-Title: \u20ac'
    assert wire.clean(value) is True, (
        'archeus/node/broker_bridge.py:88-90 (clean, :91-93 on this tree) is the filter '
        'consulted at archeus/node/broker.py:580 (the relayed-header loop, :637 on this '
        'tree); it must still admit the euro value the suite pins clean at '
        'tests/v1/unit/test_gaps21_broker_bridge_a.py:21-23')
    with pytest.raises(UnicodeEncodeError) as got:
        ('X-Title: %s' % '\u20ac').encode('latin-1')
    assert got.value.object == value, (
        'archeus/node/broker.py:604 (:661 on this tree) is the strict '
        '".encode(\'latin-1\') + body" that publishes the head broker.py:580 (:637 on '
        'this tree) admitted; the two shipped sides must disagree on exactly %r' % (value,))


def test_the_request_side_frame_is_strict_too():
    """The same wall from the other direction: `frame` encodes its head strictly."""
    framed = wire.frame(wire.Request('GET', '/x', (('X-Title', 'café'),)))
    assert isinstance(framed, bytes), 'frame must return the canonical head bytes'
    assert b'X-Title: caf\xe9' in framed, (
        'a latin-1-representable value frames fine today through '
        'broker_bridge.frame (:183-189 on this tree)')
    with pytest.raises(UnicodeEncodeError):
        wire.frame(wire.Request('GET', '/x', (('X-Title', '\u20ac'),)))


def test_the_filter_behaviour_the_suite_already_relies_on():
    """Copied, not duplicated in spirit, from tests/v1/unit/test_gaps21_broker_bridge_a.py:16-23.

    GREEN today and GREEN after any fix. If a future fix flips any assertion here,
    this file must fail — that is the point, not an accident: report the flip, never
    quietly re-pin it here.
    """
    assert wire.clean('café') is True
    assert wire.clean('€') is True
    assert wire.clean('plain value') is True
    assert wire.clean('tab' + chr(9) + 'here') is True
    assert wire.clean('') is True
    for c in (0, 8, 10, 13, 0x1b, 0x7f):
        assert wire.clean('a' + chr(c) + 'b') is False, (
            'broker_bridge.py:88-90 (clean, :91-93 on this tree) must refuse chr(%#x)' % c)


def test_the_error_handler_is_what_blesses_them():
    """The mechanism in one probe: `'replace'` turns the unencodable into b'?', which
    holds no control character, so `CTL.search` — a control-character pattern — can
    never see the difference between a value the writer can encode and one it cannot.

    Removing `'replace'` is only ONE of the two coherent fixes; widening the writer
    (broker.py:604/:607 and `frame`) is the other, and both belong to the Owner.
    """
    assert '\u20ac'.encode('latin-1', 'replace') == b'?'
    blessed = '\u20ac'.encode('latin-1', 'replace')       # what CTL actually sees
    writable = 'café'.encode('latin-1')  # what the writer can encode strictly
    assert wire.CTL.search(blessed) is None
    assert wire.CTL.search(writable) is None
