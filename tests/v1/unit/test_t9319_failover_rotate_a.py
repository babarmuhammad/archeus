"""T-3245: `failover._emit` destroys the previous log generation instead of
rotating it (claude_sessions/failover.py:122-137).

Past the cap, `_emit` reopened the same path with `mode = 'w'`, so the next
line after the cap silently deleted every earlier failover event — the sole
durable record of which model failed, with what error, when. The fix rotates
one generation: `os.replace(p, p + '.1')` over the cap, with the best-effort
contract intact (a refused rename, e.g. the log open in another process on
Windows, keeps appending and never truncates; any error stays swallowed; the
line still prints). The same change pins that the profile key a daemon
forwards with never reaches a log line (`_emit` scrubs it).

Probes (rig is the exact `log_path` seam used by
tests/test_gaps22_failover_a.py:126-128; the log lives under tmp_path, never
near a real ~/.claude):

1. test_the_past_cap_log_keeps_its_previous_generation — over-cap `p` moves to
   `p + '.1'` with its exact bytes while `p` restarts at 'fresh\\n'.
2. test_under_the_cap_nothing_rotates — green control mirroring the live pin:
   append-only below the cap, no `.1` ever appears.
3. test_rotation_is_bounded_to_one_generation — a pre-existing `.1` is
   replaced, not pushed to `.2`; the directory holds only failover.log and
   failover.log.1.
4. test_a_refused_rotation_keeps_appending_never_truncates — `os.replace`
   raising OSError must not raise out of `_emit`; `p` keeps its old bytes
   and gets the line appended; no `.1` is produced.
5. test_the_profile_key_never_reaches_the_log — an upstream error body that
   echoes the profile key, run through `_brief` and `_emit`, leaves the key
   out of failover.log.

Assertions are on file bytes and directory listings only (plus probe 4's
non-raise), never on capsys output.
"""

import json
import os

import pytest

from claude_sessions import failover


@pytest.fixture(autouse=True)
def _redirect_log(monkeypatch, tmp_path):
    """The seam tests/test_gaps22_failover_a.py:126-128 uses: the log path is
    pinned to tmp_path, so nothing near a real ~/.claude is touched."""
    monkeypatch.setattr(failover, 'log_path',
                        lambda: str(tmp_path / 'failover.log'))


def _raiser(exc):
    def raiser(*_args, **_kwargs):
        raise exc
    return raiser


def test_the_past_cap_log_keeps_its_previous_generation(tmp_path):
    p = tmp_path / 'failover.log'
    old_bytes = b'x' * (failover._LOG_MAX + 1)
    p.write_bytes(old_bytes)
    failover._emit('fresh')
    assert p.read_text(encoding='utf-8') == 'fresh\n'
    rotated = tmp_path / 'failover.log.1'
    assert rotated.exists()
    assert rotated.read_bytes() == old_bytes


def test_under_the_cap_nothing_rotates(tmp_path):
    p = tmp_path / 'failover.log'
    p.write_text('old\n', encoding='utf-8')
    failover._emit('first')
    assert p.read_text(encoding='utf-8') == 'old\nfirst\n'
    assert not (tmp_path / 'failover.log.1').exists()


def test_rotation_is_bounded_to_one_generation(tmp_path):
    p = tmp_path / 'failover.log'
    old_bytes = b'y' * (failover._LOG_MAX + 1)
    p.write_bytes(old_bytes)
    (tmp_path / 'failover.log.1').write_text('stale generation\n',
                                             encoding='utf-8')
    failover._emit('fresh')
    assert p.read_text(encoding='utf-8') == 'fresh\n'
    assert (tmp_path / 'failover.log.1').read_bytes() == old_bytes
    assert sorted(os.listdir(tmp_path)) == ['failover.log', 'failover.log.1']


def test_a_refused_rotation_keeps_appending_never_truncates(tmp_path, monkeypatch):
    p = tmp_path / 'failover.log'
    old = 'z' * (failover._LOG_MAX + 1)
    p.write_text(old, encoding='utf-8')
    monkeypatch.setattr(failover.os, 'replace', _raiser(OSError))
    failover._emit('fresh')          # must not raise, must not destroy the old generation
    assert p.read_text(encoding='utf-8') == old + 'fresh\n'
    assert not (tmp_path / 'failover.log.1').exists()


def test_the_profile_key_never_reaches_the_log(tmp_path, monkeypatch):
    key = 'ak-PROFILE-KEY-0123456789'
    monkeypatch.setattr(failover, '_SERVING', 'p1')
    monkeypatch.setattr(failover._c, 'provider_profile',
                        lambda pid, s=None: {'id': pid, 'api_key': key} if pid == 'p1' else None)
    echoed = json.dumps({'error': {'message': 'invalid key ' + key}}).encode()
    failover._emit('HTTP 401 %s -> next' % failover._brief(echoed))
    assert key not in (tmp_path / 'failover.log').read_text(encoding='utf-8')


def test_the_profile_key_is_replaced_by_a_marker_in_the_log(tmp_path, monkeypatch):
    key = 'ak-PROFILE-KEY-0123456789'
    monkeypatch.setattr(failover, '_SERVING', 'p1')
    monkeypatch.setattr(failover._c, 'provider_profile',
                        lambda pid, s=None: {'id': pid, 'api_key': key} if pid == 'p1' else None)
    failover._emit('upstream said ' + key)
    assert (tmp_path / 'failover.log').read_text(encoding='utf-8') == 'upstream said [redacted]\n'


def test_a_log_exactly_at_the_cap_does_not_rotate(tmp_path):
    p = tmp_path / 'failover.log'
    p.write_bytes(b'x' * failover._LOG_MAX)
    failover._emit('fresh')
    assert not (tmp_path / 'failover.log.1').exists()
    assert p.read_text(encoding='utf-8').endswith('fresh\n')


def test_each_line_is_printed_to_stdout_as_it_is_logged(tmp_path, capsys):
    failover._emit('first')
    assert capsys.readouterr().out == 'first\n'
