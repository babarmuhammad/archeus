"""T-3419: pin that bomless_utf16_readings returns ALL readings scoring above
zero, not only the winner, and the edge-case guards around it."""

from claude_sessions.textdecode import bomless_utf16, bomless_utf16_readings


# --- (1) Both readings are kept when both score above zero ---

# b'\x41\x00\x00\x42':
#   LE: U+0041='A' (ASCII), U+4200 (printable CJK) -> score 1
#   BE: U+4100 (printable CJK), U+0042='B' (ASCII) -> score 1
BOTH_POSITIVE = b'\x41\x00\x00\x42'


def test_both_utf16_readings_returned():
    """bomless_utf16_readings must return BOTH readings, not just the winner."""
    readings = bomless_utf16_readings(BOTH_POSITIVE)
    assert len(readings) == 2, (
        f"Expected 2 readings (LE and BE both score > 0), got {len(readings)}"
    )
    # Each reading is a (score, text) tuple.
    scores = [r[0] for r in readings]
    texts = [r[1] for r in readings]
    assert all(s > 0 for s in scores), f"All scores must be positive: {scores}"
    # LE reading starts with 'A', BE reading ends with 'B'.
    assert texts[0].startswith('A'), f"LE reading should start with 'A': {texts[0]!r}"
    assert texts[1].endswith('B'), f"BE reading should end with 'B': {texts[1]!r}"


def test_both_readings_are_distinct():
    """The two readings must have different text (opposite endianness)."""
    readings = bomless_utf16_readings(BOTH_POSITIVE)
    assert len(readings) == 2
    assert readings[0][1] != readings[1][1], "LE and BE texts must differ"


# --- (2) bomless_utf16 returns the higher-scoring text ---

# Asymmetric: more [a,0] pairs than [0,b] pairs so LE scores higher.
ASYMMETRIC = b'\x41\x00\x42\x00\x43\x00\x00\x44'


def test_bomless_utf16_returns_best():
    """bomless_utf16 returns the text with the highest score."""
    readings = bomless_utf16_readings(ASYMMETRIC)
    assert len(readings) == 2
    best_expected = max(readings, key=lambda r: r[0])
    best_actual = bomless_utf16(ASYMMETRIC)
    assert best_actual == best_expected[1]
    # LE reading has 3 ASCII chars (A, B, C) -> score 3; BE has 1 (D) -> score 1.
    assert best_actual.startswith('ABC')


def test_bomless_utf16_not_none_when_readings_exist():
    """bomless_utf16 returns a string when at least one reading scores above zero."""
    result = bomless_utf16(ASYMMETRIC)
    assert isinstance(result, str)
    assert len(result) > 0


def test_bomless_utf16_no_readings_returns_none():
    """bomless_utf16 returns None when no reading scores above zero."""
    # b'\x00\x00\x00\x00': both readings have NUL -> dropped -> [].
    assert bomless_utf16(b'\x00\x00\x00\x00') is None


# --- (3) Odd length or no NUL byte returns [] ---


def test_odd_length_returns_empty():
    assert bomless_utf16_readings(b'\x41') == []
    assert bomless_utf16_readings(b'\x41\x00\x42') == []
    assert bomless_utf16_readings(b'\x00') == []


def test_no_nul_byte_returns_empty():
    assert bomless_utf16_readings(b'\x41\x42') == []
    assert bomless_utf16_readings(b'\x41\x42\x43\x44') == []


# --- (4) A reading that contains NUL is dropped ---


def test_nul_in_reading_drops_both():
    """b'\\x00\\x00' decodes to U+0000 in both endiannesses -> both readings dropped."""
    # Even length, raw contains NUL byte (passes the guard), but both
    # decoded texts will include U+0000.
    raw = b'\x41\x00\x00\x00'
    # LE: 'A', U+0000 -> dropped.  BE: U+4100, U+0000 -> dropped.
    readings = bomless_utf16_readings(raw)
    assert readings == []


def test_nul_in_one_reading_position():
    """Inserting b'\\x00\\x00' at the end drops both readings that would otherwise
    be valid, proving the NUL-in-text filter fires."""
    # Without the NUL pair: both readings positive.
    valid = bomless_utf16_readings(BOTH_POSITIVE)
    assert len(valid) == 2

    # With b'\x00\x00' appended: both readings now contain U+0000 -> dropped.
    with_nul = BOTH_POSITIVE + b'\x00\x00'
    assert bomless_utf16_readings(with_nul) == []
