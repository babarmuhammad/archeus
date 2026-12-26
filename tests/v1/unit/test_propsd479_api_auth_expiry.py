"""T-3324 (F4 of QWEN-REVIEW-T-9476): `archeus/api/auth.py:80-90`, `live()`'s
last line, compared two independently formatted ISO-8601 *strings*, so an
unparseable `expires_at` never expired (fail-open on the authentication path)
and an offset-form expiry was judged by its spelling, not its instant.

The three callers of `live` are `archeus/api/server.py:301`,
`archeus/api/sse.py:155` and `archeus/core/runtime.py:600`; all three take a
True answer as "authenticate this device". The fix is to compare instants via
`archeus/core/domain/instants.py:instant` (naive means UTC, never local time,
T-106 r4), fail-closed on either side.

Probes RED before the fix: `test_an_expiry_that_is_not_a_time_is_dead` (1),
`test_an_expiry_in_another_offset_is_judged_by_instant_not_by_spelling` (2)
and `test_the_boundary_is_the_same_instant_in_either_spelling` (3). The other
three tests are green before and after: the repo-written shapes and the two
boundary pins this fix must preserve — `tests/v1/unit/test_gaps_api_auth.py:77-80`
and `tests/v1/unit/test_gaps27_api_auth_origin_b.py:111-113` (strict `>`).

No server, no OS subprocess, no network, no sleep, no clock patching: every
probe passes `now=` explicitly except the repo-shapes control, which pins the
`now_iso()` leg. The `_cred` builder is copied from
`tests/v1/unit/test_gaps_api_auth.py:70-80`, never imported.
"""

import os
import time

import pytest

from archeus.api import auth


def _cred(**over):
    """A `queries.credential` row (queries.py:165-180): the nine keys that
    function returns, with a hash matching what the probe presents."""
    t = auth.new_token()
    c = dict(token_hash=auth.token_hash(t), principal_id='prn_x', device_id='dvc_x',
             device_state='ACTIVE', device_origin='local', device_paired=True,
             scopes=('observe',), expires_at=None, revoked_at=None)
    c.update(over)
    return c, auth.token_hash(t)


# ── probe 1 (RED): an expiry that is not a time must be dead, not eternal ──

@pytest.mark.parametrize('junk', ('never', 'someday', 'NULL', 'true', 'yes',
                                  'expiry-pending'))
def test_an_expiry_that_is_not_a_time_is_dead(junk):
    """auth.py:90 `cred['expires_at'] > (now or now_iso())`: every one of these
    strings sorts above the timestamp `now_iso()` produces ('never' > '2026-...'
    is True on the first character), so the text compare answered True forever
    and the row never expired — fail-open on the authentication path. With
    `instant` an unparseable expiry is None, and an authentication decision is
    never made from a string neither side can read."""
    c, h = _cred(expires_at=junk)
    assert auth.live(c, h, now='2026-12-01T00:00:00.000Z') is False


# ── probe 2 (RED): an expiry in another offset is judged by its instant ──

def test_an_expiry_in_another_offset_is_judged_by_instant_not_by_spelling():
    """auth.py:90: '2026-12-01T01:00:00+02:00' IS 2026-11-30T23:00:00Z, an hour
    in the past, yet '2026-12-01T01:...' > '2026-12-01T00:...' is True on the
    text, so the credential was accepted although it expired an hour ago; the
    same instant written '...T00:00:00.000Z' is refused
    (test_gaps_api_auth.py:79). The control (a day out, still offset form) is
    green both sides and keeps the fix from becoming "refuse everything with
    an offset"."""
    c, h = _cred(expires_at='2026-12-01T01:00:00+02:00')
    assert auth.live(c, h, now='2026-12-01T00:00:00.000Z') is False      # expired an hour ago
    c, h = _cred(expires_at='2026-12-02T01:00:00+02:00')
    assert auth.live(c, h, now='2026-12-01T00:00:00.000Z') is True       # still a day out


# ── probe 3 (RED): the boundary is the instant, not its spelling ──

def test_the_boundary_is_the_same_instant_in_either_spelling():
    """auth.py:90: '2026-12-01T02:00:00+02:00' and '2026-12-01T00:00:00Z' are
    both exactly `now`, where strict `>` says dead. The text compare said True
    for both — 'Z' (0x5A) sorts above '.' (0x2E), and '02:...' beats '00:...'
    — so a just-expired credential was alive in one spelling and dead in the
    other. Restates the pins of test_gaps_api_auth.py:77-80 and
    test_gaps27_api_auth_origin_b.py:111-113 across formats; the fix must not
    soften `>`."""
    c, h = _cred(expires_at='2026-12-01T02:00:00+02:00')
    assert auth.live(c, h, now='2026-12-01T00:00:00.000Z') is False      # exactly at, offset form
    c, h = _cred(expires_at='2026-12-01T00:00:00Z')
    assert auth.live(c, h, now='2026-12-01T00:00:00.000Z') is False      # exactly at, Z form


# ── green controls: the shapes this repo writes, and the ms boundary ──

@pytest.mark.parametrize('e', ('2999-01-01T00:00:00.000Z', '2999-01-01T00:00:00+00:00',
                               '2999-01-01T00:00:00.000+00:00'))
def test_the_shapes_this_repo_writes_answer_the_same_as_before(e):
    """auth.py:70-77: `iso()`/`now_iso()` write the `.000Z` shape, and
    `datetime.isoformat()` without the Z substitution yields `+00:00`
    (test_gaps20_application_authorization_a.py:24,
    test_gaps27_app_authorization_automations_a.py:446). All live on the
    `now_iso()` leg (no `now=`), and a None expiry is a credential that does
    not expire. Green before the fix, green after."""
    c, h = _cred(expires_at=e)
    assert auth.live(c, h) is True
    c, h = _cred(expires_at=None)
    assert auth.live(c, h) is True


def test_the_milliseconds_boundary_the_suite_already_pins_still_holds():
    """tests/v1/unit/test_gaps_api_auth.py:77-80 restated so a future
    "improvement" cannot drift the strict `>` of auth.py:90 into `>=`: one ms
    before alive, exactly at dead, one ms after dead. Green both sides; this
    is the guard that proves the fix kept `>`."""
    c, h = _cred(expires_at='2030-01-01T00:00:00.000Z')
    assert auth.live(c, h, now='2029-12-31T23:59:59.999Z') is True       # one ms before: alive
    assert auth.live(c, h, now='2030-01-01T00:00:00.000Z') is False      # exactly at: dead
    assert auth.live(c, h, now='2030-01-01T00:00:00.001Z') is False      # and after


# ── anti-astimezone() pin: a naive expiry is the UTC instant, not local ──

@pytest.fixture
def zone_utc_minus_7():
    """TZ='ABC+7': a POSIX zone string (UTC-7, no DST), so no tzdata file is
    consulted and the answer cannot depend on the image's zone table. Set
    through os.environ, not monkeypatch: `monkeypatch` does not know that
    `time.tzset()` must follow the variable, and teardown must call it again
    after restoring TZ."""
    if not hasattr(time, 'tzset'):  # Windows: the C runtime has no tzset, so the local zone cannot be moved here
        pytest.skip('time.tzset is POSIX only')
    previous = os.environ.get('TZ')
    os.environ['TZ'] = 'ABC+7'
    time.tzset()
    try:
        yield
    finally:
        if previous is None:
            del os.environ['TZ']
        else:
            os.environ['TZ'] = previous
        time.tzset()


def test_a_naive_expiry_is_the_utc_instant_whatever_the_machines_zone(zone_utc_minus_7):
    """THE anti-`astimezone()` pin (instants.py:9-10, T-106 r4: naive is UTC,
    never local time). Both rows are green today by text order and must stay
    green; row (a) is exactly the one a "fix" written as
    `datetime.fromisoformat(cred['expires_at']).astimezone(...)` would break:
    under this zone (UTC-7) that reading moves the naive stamp to
    2026-12-01T07:00:00Z — three hours in the future — and answers True,
    while `instant` keeps it at 00:00 UTC, three hours gone. Host has
    `time.tzset` (POSIX); if it ever lacks one, report that rather than
    skipping."""
    c, h = _cred(expires_at='2026-12-01T00:00:00')
    assert auth.live(c, h, now='2026-12-01T03:00:00.000Z') is False      # 00:00 UTC: gone
    c, h = _cred(expires_at='2026-12-01T10:00:00')
    assert auth.live(c, h, now='2026-12-01T03:00:00.000Z') is True       # 10:00 UTC: ahead


def test_a_paired_credential_without_an_expiry_is_dead_and_a_local_one_lives():
    # p15 D8: paired credentials expire; only local and launch ones carry none (Codex r80-1)
    paired, h = _cred(device_origin='paired', expires_at=None)
    assert auth.live(paired, h) is False
    local, h = _cred(device_origin='local', expires_at=None)
    assert auth.live(local, h) is True
