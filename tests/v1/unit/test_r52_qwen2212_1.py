"""R52 verification of the Qwen T-2212 audit (core application, part 2). One probe per
claim that survived the read of the current code: the digest of a pinned project MCP
opt-in is not erased by a re-save that omits it (F4). The security gate it guards
changes what may load, so it stays a strict xfail and is reported, not fixed. The
helpers are the optins tests' own (imported, not copied).
"""

import pytest

from archeus.infra.db import Database
from v1.unit.test_gaps_core_application_optins import opt, opt_rows, principal, project

DIGEST = 'a' * 64


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def user(db):
    return principal(db, 'user_device')


def test_a_pinned_project_mcp_opt_in_resaved_without_its_digest_keeps_the_pin(db, user):
    pid = project(db, user)
    opt(db, user, pid, 'mcp', 'gh', True, digest=DIGEST)
    try:
        opt(db, user, pid, 'mcp', 'gh', True)
    except ValueError:
        return                      # refusing the request is also a correct answer
    (row,) = opt_rows(db, kind='mcp', name='gh')
    assert row.entity.digest == DIGEST


def test_a_re_save_naming_a_new_digest_replaces_the_pin(db, user):
    pid = project(db, user)
    opt(db, user, pid, 'mcp', 'gh', True, digest=DIGEST)
    opt(db, user, pid, 'mcp', 'gh', True, digest='b' * 64)
    (row,) = opt_rows(db, kind='mcp', name='gh')
    assert row.entity.digest == 'b' * 64


def test_a_pin_with_a_lone_surrogate_is_refused_by_both_halves_of_the_pin():
    """hash_pin refuses it (strict utf-8); the verifier must agree: a record built from its
    surrogatepass bytes never verifies, so no PIN the set side refuses can be matched."""
    import hashlib
    from archeus.core.application import commands
    lone = '\ud800' * 6
    with pytest.raises(ValueError):
        commands.hash_pin(lone)
    salt = bytes(16)
    record = 'pbkdf2_sha256$%d$%s$%s' % (commands.PIN_ITERATIONS, salt.hex(), hashlib.pbkdf2_hmac(
        'sha256', lone.encode('utf-8', 'surrogatepass'), salt, commands.PIN_ITERATIONS).hex())
    assert commands.pin_matches(record, lone) is False
