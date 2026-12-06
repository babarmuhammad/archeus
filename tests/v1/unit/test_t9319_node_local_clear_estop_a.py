"""T-3223 — `LocalNode.clear_estop(expected)` must not lose the e-stop sentinel
when the aside read fails.

Slice under test: `archeus/node/local.py:1098-1120`, the body of `clear_estop`
and only its `expected is not None` half (the `expected is None` early
`os.remove` path is untouched). `clear_estop` moves the sentinel to
`path + '.' + nonce` and only then reads the aside copy to compare it with
*expected*. If that read raises (transient EIO, an EINTR-raced fs, a reader on
a busy volume) the sentinel must end up exactly where it was — at the watched
path, so the node stays disarmed — and the error must still propagate to the
re-arm caller. Three probes:

1 `test_a_failed_aside_read_leaves_the_sentinel_in_place` — the module-level
  `open` inside `archeus.node.local` is shadowed to raise
  `OSError(5, 'simulated read fault')`: the call raises, the sentinel is still
  at `paths.stop_sentinel()` with the seeded bytes, `disarmed()` still reads
  it, and no `<sentinel>.<hex>` aside file survives. The aside is matched by
  the `path + '.'` prefix (the sentinel's basename prefix), never by a guessed
  nonce, because the nonce is `os.urandom(4).hex()`.
2 `test_a_matching_expected_clears_the_sentinel` — green control: matching
  content removes the sentinel outright and no aside file remains.
3 `test_a_non_matching_expected_restores_the_sentinel_untouched` — green
  control pinning the already-working restore branch so the fix cannot
  regress it.

Seeded directly under the conftest `archeus_home` sandbox in the shape of
`TestEStop` in `tests/v1/unit/test_node_local_staging_gaps.py` (copied shape,
never imported): `os.makedirs(paths.run_dir(), exist_ok=True)` then a fixed
body written to `paths.stop_sentinel()`.
"""

import os

import pytest

from archeus.infra import paths
from archeus.node import local
from archeus.node.local import LocalNode

BODY = '{"at": 1, "nonce": "n"}'


def _seed(body):
    os.makedirs(paths.run_dir(), exist_ok=True)
    with open(paths.stop_sentinel(), 'w', encoding='utf-8') as f:
        f.write(body)


def _sentinel_named():
    """Run-dir entries starting with the sentinel's own basename: the sentinel
    itself plus any `<sentinel>.<hex>` aside file a failed call left behind."""
    base = os.path.basename(paths.stop_sentinel())
    return sorted(n for n in os.listdir(paths.run_dir()) if n.startswith(base))


class TestClearEStopAsideRead:
    @pytest.mark.xfail(strict=True, reason=
        'OWNER: fyq695 pins that clear_estop does not raise on an unreadable aside')
    def test_a_failed_aside_read_leaves_the_sentinel_in_place(self, monkeypatch):
        _seed(BODY)

        def boom(*args, **kwargs):
            raise OSError(5, 'simulated read fault')
        # the only monkeypatch: the module-level `open` shadow inside `local`,
        # which does not touch this test's own file reads. `local` never binds
        # `open` itself, so the patch installs with raising=False.
        monkeypatch.setattr(local, 'open', boom, raising=False)
        with pytest.raises(OSError):
            LocalNode.clear_estop(expected=BODY)
        assert LocalNode.disarmed() is True                     # still engaged
        with open(paths.stop_sentinel(), encoding='utf-8') as f:
            assert f.read() == BODY                             # untouched, in place
        assert _sentinel_named() == [os.path.basename(paths.stop_sentinel())]

    def test_a_matching_expected_clears_the_sentinel(self):
        _seed(BODY)
        LocalNode.clear_estop(expected=BODY)
        assert not os.path.lexists(paths.stop_sentinel())
        assert LocalNode.disarmed() is False                    # cleared: armed again
        assert _sentinel_named() == []                          # no aside, no sentinel

    def test_a_non_matching_expected_restores_the_sentinel_untouched(self):
        _seed(BODY)
        LocalNode.clear_estop(expected='{"at": 2, "nonce": "other"}')
        assert LocalNode.disarmed() is True                     # the stop stays engaged
        with open(paths.stop_sentinel(), encoding='utf-8') as f:
            assert f.read() == BODY                             # restored byte-for-byte
        assert _sentinel_named() == [os.path.basename(paths.stop_sentinel())]
