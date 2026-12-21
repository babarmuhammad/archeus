"""Provider resets and breaker times, read once where they are read (T-106).

The router is import-free (router.py, boundary B1): the snapshot builder parses
a provider's free-text reset with `ahead` and hands the router two strings for
it: `at`, the instant as written (the text a decision carries, offset kept), and
`key`, the same instant in UTC (ms, Z). The router sorts and compares by `key`
only, so readings in different zones order by instant. P11 parses a stored limit
with `instant`. Naive values are UTC, never local time (T-106 r4), and nothing goes
through timestamp() (OSError on Windows outside 1970-2038, T-106 r2). A stamp whose
UTC instant is outside 1970 to 3000 is not a time (`instant` is None) on every platform.
"""

import re
from datetime import datetime, timezone

#: the only zone a stamp may carry: upper-case Z or a ±HH:MM offset (Q380). The expiry check
#: in authorization reads the same regex, so one stamp means one instant everywhere.
ZONE = re.compile(r'(Z|[+-][0-9]{2}:[0-9]{2})$')

_FIRST = datetime(1970, 1, 1, tzinfo=timezone.utc)
_LAST = datetime(3000, 12, 31, 23, 59, 59, 999999, tzinfo=timezone.utc)


def _shaped(iso):
    """The layout 3.10 and 3.11+ agree on: extended date, an optional `T` or space time,
    no comma fraction, no 24 hour (3.14 reads 24:00 as next day's midnight), and a zone
    tail that is only Z or ±HH:MM (fromisoformat takes `+0200`, `+02` and `z` on some
    Pythons and not others, T-9681 F1/F2)."""
    return ((iso[4:5], iso[7:8]) == ('-', '-') and iso[10:11] in ('', 'T', ' ')
            and iso[11:13] != '24' and ',' not in iso
            and (ZONE.search(iso) is not None or not re.search(r'[Zz+-]', iso[10:])))


def _micro(iso):
    """RFC 3339 fractions as the six digits 3.10 reads: cut past six (T-2141), padded
    with zeros below it (`.5` is 500000 microseconds, not a refused time)."""
    head, dot, frac = iso.partition('.')
    n = 0
    while n < len(frac) and '0' <= frac[n] <= '9':
        n += 1
    if not n:
        return iso
    return head + dot + (frac[:n] + '000000')[:6] + frac[n:]


def instant(iso):
    """The aware instant of a reset or breaker time, or None when it is not a time."""
    if not isinstance(iso, str) or not _shaped(iso):
        return None
    try:
        at = datetime.fromisoformat(_micro(iso.replace('Z', '+00:00')))
    except ValueError:
        return None
    at = at if at.tzinfo is not None else at.replace(tzinfo=timezone.utc)
    try:
        utc = at.astimezone(timezone.utc)
    except (OverflowError, ValueError):
        return None
    # the range Windows converts to local time (Q337, owner 403), explicit so every platform agrees
    return at if _FIRST <= utc <= _LAST else None


def _ms(at):
    """*at* with its microseconds cut to milliseconds: the instant as written (T-106 r5)."""
    return at.replace(microsecond=at.microsecond // 1000 * 1000)


def _written(at):
    """{'at', 'key'} for an aware instant in milliseconds, or None when its UTC form is
    outside the platform's range (a provider's value at year 9999 with an offset)."""
    try:
        key = at.astimezone(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
    except (OverflowError, ValueError):
        return None
    return {'at': at.isoformat(timespec='milliseconds').replace('+00:00', 'Z'), 'key': key}


def ahead(iso, now):
    """The written instant of a readable reset after *now* (an aware datetime), else
    None. The check and the written text use the same instant (T-106 r5)."""
    at = instant(iso)
    if at is None or now is None:
        return None
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    at = _ms(at)
    return None if at <= now else _written(at)
