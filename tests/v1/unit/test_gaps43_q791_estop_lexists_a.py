"""T-3179 (T-9077 finding 1, PINNED in .collab/QWEN-REVIEW-T-9077-qwen.md): how the
e-stop sentinel is read.

The contract is `paths.stop_sentinel()` — `<ARCHEUS_HOME>/run/STOP` is the e-stop
sentinel and "P9 only reads whether it exists (every policy decision is DENY while it
does)". `authorization.estop_armed()` is the single answer behind that DENY: it is the
engine's `estop` key (`authorization.context()`, authorization.py:135), the reason
`automations._waiting` reports 'Core disarmed' (automations.py:265) and the check
`automations._claim` makes before requesting work (automations.py:325). So a sentinel
that is on disk but cannot be statted must answer armed: `os.path.exists` follows the
final link and returns False for every `stat()` error (ENOENT, ELOOP, EACCES, ENOTDIR),
which would let Core dispatch while the operator's sentinel is pressed. `paths._no_links`
(paths.py:175-178) already distrusts `exists` for exactly this reason and reads
`os.path.lexists` instead.

Seams only, copied from tests/v1/unit/test_gaps27_app_authorization_automations_a.py:115-118:
`AZ.paths.stop_sentinel` is pointed under `tmp_path`, so nothing here reads or writes a real
ARCHEUS_HOME, and the links are plain `os.symlink` calls under `tmp_path`. Assertions are on
the returned booleans and on the recorded `os.path.exists` value only, never on log text.

The card routed probes 1 and 2 as red `@pytest.mark.xfail(strict=True)` against
`os.path.exists` at authorization.py:122. They are GREEN in this tree and are written as
pins: authorization.py:123-124 no longer calls `os.path.exists` — it delegates to the shared
`paths.sentinel_present(paths.stop_sentinel())` / `paths.sentinel_present` reading (paths.py:220-231, `os.path.lexists`
plus a fail-closed `lstat`), which the fyq426 pass also routed the sibling readers through
(core/runtime.py:261, core/calls.py:115) and pinned in tests/test_fyq426_rows.py:44-50. The
card's reason is kept below, at the marker's place: a strict xfail on an arm that is already
correct reads FAILED (XPASS) and would bury the one signal this file exists to keep — that
a dangling or looping STOP still arms, and that the answer is never `isfile`/`islink`.
"""

import os

import pytest

from archeus.core.application import authorization as AZ
from archeus.infra import paths


def _link(target, link):
    try:
        os.symlink(target, link)
    except OSError:
        pytest.skip('this account cannot create symlinks')


def _no_stop(monkeypatch, tmp_path):
    """The seam of tests/v1/unit/test_gaps27_app_authorization_automations_a.py:115-118."""
    stop = tmp_path / 'STOP'
    monkeypatch.setattr(AZ.paths, 'stop_sentinel', lambda: str(stop))
    return stop


# The card's probe 1 — RED against the routed source line, GREEN here (see the docstring):
# T-9077 F1: authorization.py:122 read the sentinel with os.path.exists, which follows the
# link and swallows ENOENT/ELOOP, so a sentinel that exists cannot be read as present and
# the builtin:estop DENY is never injected.
def test_a_dangling_sentinel_still_answers_armed(monkeypatch, tmp_path):
    stop = _no_stop(monkeypatch, tmp_path)
    _link(str(tmp_path / 'gone'), str(stop))            # the target is never created
    assert paths.sentinel_present(paths.stop_sentinel()) is True
    assert AZ.estop_armed() is True
    # the mechanism, recorded in the same probe: `exists` follows the final link, so an
    # isfile-based "fix" answers False here and could not pass this test
    assert os.path.exists(str(stop)) is False


# The card's probe 2 — same note. `STOP -> STOP` is the case no operator cleans up by hand,
# and `exists` is False for a loop too.
def test_a_sentinel_that_links_to_itself_still_answers_armed(monkeypatch, tmp_path):
    stop = _no_stop(monkeypatch, tmp_path)
    _link(str(stop), str(stop))
    assert paths.sentinel_present(paths.stop_sentinel()) is True
    assert AZ.estop_armed() is True
    assert os.path.exists(str(stop)) is False


# control 3: arming is not the default
def test_no_sentinel_at_all_answers_disarmed(monkeypatch, tmp_path):
    stop = _no_stop(monkeypatch, tmp_path)
    assert not os.path.lexists(str(stop))
    assert paths.sentinel_present(paths.stop_sentinel()) is False
    assert AZ.estop_armed() is False


# control 4: the pin of tests/v1/unit/test_gaps27_app_authorization_automations_a.py:463-467,
# restated so a fix cannot quietly narrow it — the sentinel is contentless, what is written
# into it (an e-stop nonce, P11) never changes the answer
def test_a_real_sentinel_answers_armed_whether_empty_or_holding_a_nonce(monkeypatch, tmp_path):
    stop = _no_stop(monkeypatch, tmp_path)
    stop.write_text('', encoding='utf-8')
    assert paths.sentinel_present(paths.stop_sentinel()) is True
    assert AZ.estop_armed() is True
    stop.write_text('estop-2f6b1c', encoding='utf-8')
    assert paths.sentinel_present(paths.stop_sentinel()) is True
    assert AZ.estop_armed() is True


# control 5: the rule is "something is there", not "a readable regular file is there", so the
# reading must never become isfile
def test_a_directory_planted_at_the_sentinel_path_answers_armed(monkeypatch, tmp_path):
    stop = _no_stop(monkeypatch, tmp_path)
    os.mkdir(str(stop))
    assert paths.sentinel_present(paths.stop_sentinel()) is True
    assert AZ.estop_armed() is True
    assert os.path.exists(str(stop)) is True
