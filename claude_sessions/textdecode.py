"""Read text whose encoding is only guessed: BOM-less UTF-16 from Node, iconv and .NET."""


def bomless_utf16_readings(raw):
    """Every reading of the body as BOM-less UTF-16 that scores above zero, as
    (score, text) pairs. Scanners need all of them: a padded file can make the
    other endianness outscore the payload.

    Both endiannesses are scored: a swapped-end reading of a Latin document is
    all printable CJK code points, so printability alone cannot tell them apart.
    Score = ASCII characters minus non-printable ones; a NUL in the output means
    a binary. A BOM-less UTF-16 file with no ASCII at all is refused on purpose.
    """
    if len(raw) % 2 or b'\x00' not in raw:
        return []
    # trailing zero code units are padding, not text: strip them before judging.
    # A NUL left inside the text still refuses the reading (the check below).
    end = len(raw)
    while end >= 2 and raw[end - 2:end] == b'\x00\x00':
        end -= 2
    raw = raw[:end]
    readings = []
    for cand in ('utf-16-le', 'utf-16-be'):
        try:
            text = raw.decode(cand)
        except UnicodeDecodeError:
            continue
        if '\x00' in text:
            continue
        score = (sum(1 for c in text if ord(c) < 0x80)
                 - sum(1 for c in text if not (c.isprintable() or c in '\r\n\t')))
        if score > 0:
            readings.append((score, text))
    return readings


def bomless_utf16(raw):
    """The best-scoring reading from bomless_utf16_readings, or None."""
    readings = bomless_utf16_readings(raw)
    return max(readings, key=lambda r: r[0])[1] if readings else None
