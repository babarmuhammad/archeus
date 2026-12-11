"""Read text whose encoding is only guessed: BOM-less UTF-16 from Node, iconv and .NET."""


def bomless_utf16(raw):
    """The body as text when it reads as BOM-less UTF-16, else None.

    Both endiannesses are scored: a swapped-end reading of a Latin document is
    all printable CJK code points, so printability alone cannot tell them apart.
    Score = ASCII characters minus non-printable ones; a NUL in the output means
    a binary. A BOM-less UTF-16 file with no ASCII at all is refused on purpose.
    """
    if len(raw) % 2 or b'\x00' not in raw:
        return None
    best = None
    for cand in ('utf-16-le', 'utf-16-be'):
        try:
            text = raw.decode(cand)
        except UnicodeDecodeError:
            continue
        if '\x00' in text:
            continue
        score = (sum(1 for c in text if ord(c) < 0x80)
                 - sum(1 for c in text if not (c.isprintable() or c in '\r\n\t')))
        if score > 0 and (best is None or score > best[0]):
            best = (score, text)
    return best[1] if best else None
