"""T-3458: the pending request and the mailbox must be private under a permissive umask.

`hook._reserve` (archeus/harnesses/hook.py) writes the request — the hook token and
the tool's own input — through the plain text API, and `hook._mailbox` creates the
box with `os.makedirs(box, exist_ok=True)` and no mode, so both land on the default
`0o666 & ~umask` / `0o777 & ~umask`. Under a permissive umask a local reader gets an
execution's hook token. `archeus/infra/discovery.py` already creates its account
secret with an explicit `0o600`; this pin asks the mailbox for the same care.

Everything runs under the test's own `tmp_path`, with `os.umask(0)` set before the
calls and restored in a `finally` (the leak is the umask reaching the create, so the
probe has to widen it). No network, subprocess, sleep, thread, real account home or
path outside `tmp_path`. The sequence scan, the exclusive `<seq>.lock` create, the
flush/fsync-before-rename order and the `except BaseException` cleanup are owned by
`test_gaps_harnesses_hook.py` (H10a/H10b/H10c) and `test_pins_harnesses_hook.py`;
nothing here re-pins their mechanisms, and nothing here asserts a mode on `.lock`.
"""

import json
import os
import stat

import pytest

from archeus.harnesses import hook

#: a request with the credential shape `run` builds (hook.py:253-256): token + tool input
BODY = {'token': 'tok-abc', 'tool': 'PreToolUse', 'input': {'command': 'rm -rf /'},
        'nonce': 'n1'}


def _mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def test_reserve_publishes_the_request_private_even_at_umask_0(tmp_path):
    """THE FILE PIN: the `.req.json` `os.replace` leaves behind carries the hook
    token and the tool input, and must be 0o600 whatever the process umask is.
    A plain `open(part, 'w')` is 0o666 & ~umask, so at umask 0 today's code answers
    0o666 and this assertion is the pin."""
    box = tmp_path / 'req'
    os.makedirs(box)
    old = os.umask(0)
    try:
        seq = hook._reserve(str(box), BODY)
        published = os.path.join(str(box), '%d.req.json' % seq)
        if os.name == 'posix':
            assert _mode(published) == 0o600
    finally:
        os.umask(old)


def test_mailbox_directory_is_private_even_at_umask_0(tmp_path):
    """THE DIRECTORY PIN: `os.makedirs(box, exist_ok=True)` with no mode is
    0o777 & ~umask; the box Core and the execution share must be 0o700 even when
    the process umask is wide open. Guarded on `os.name`, never skipped: on
    Windows a mode assertion is not a test, so it is simply not made."""
    if os.name == 'posix':
        old = os.umask(0)
        try:
            hook._mailbox(str(tmp_path / 'box2'))
            assert _mode(tmp_path / 'box2') == 0o700
        finally:
            os.umask(old)


def test_the_published_name_round_trips_and_no_part_survives_at_umask_0(tmp_path):
    """KEEPER (green today and after): the published name is exactly
    `<seq>.req.json`, the box holds exactly `['1.lock', '1.req.json']` (no `.part`
    survives the rename), and the body still round-trips — the token and the tool
    input arrive intact, `seq` added, which is all Core ever reads."""
    box = tmp_path / 'req'
    os.makedirs(box)
    old = os.umask(0)
    try:
        seq = hook._reserve(str(box), BODY)
        assert seq == 1
        assert sorted(os.listdir(str(box))) == ['1.lock', '1.req.json']
        assert not [n for n in os.listdir(str(box)) if n.endswith('.part')]
        with open(os.path.join(str(box), '1.req.json'), encoding='utf-8') as f:
            assert json.load(f) == dict(BODY, seq=seq)
    finally:
        os.umask(old)


def test_two_reserves_stay_sequential_at_umask_0(tmp_path):
    """KEEPER (green today and after): the next number is scanned from the box,
    not counted in memory, so two reservations in a row are still [1, 2] — the
    private create may not spend, skip or reuse a number."""
    box = tmp_path / 'req'
    os.makedirs(box)
    old = os.umask(0)
    try:
        assert [hook._reserve(str(box), BODY) for _ in range(2)] == [1, 2]
        assert sorted(os.listdir(str(box))) == ['1.lock', '1.req.json',
                                                '2.lock', '2.req.json']
    finally:
        os.umask(old)


def test_a_failed_fsync_still_raises_and_leaves_no_published_request(tmp_path, monkeypatch):
    """KEEPER (green today and after), the fail-closed shape owned by
    test_pins_harnesses_hook.py:190-218: when `os.fsync` raises, `_reserve` still
    raises, `1.req.json` is absent (the rename never happened) and no `.part` is
    left behind — a request that never reached the disk is never published."""
    box = tmp_path / 'req'
    os.makedirs(box)

    def boom(fd):
        raise OSError(5, 'the disk refused')

    monkeypatch.setattr(os, 'fsync', boom)
    old = os.umask(0)
    try:
        with pytest.raises(OSError):
            hook._reserve(str(box), BODY)
        assert not os.path.exists(os.path.join(str(box), '1.req.json'))
        assert not [n for n in os.listdir(str(box)) if n.endswith('.part')]
    finally:
        os.umask(old)
