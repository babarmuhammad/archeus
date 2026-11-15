"""T-2170: probes for `archeus/node/mxc_outcome.py`, `mxc_cancel.py` and `mxc_pins.py`
(with `mxc_pins.json`), the gaps the existing mxc suites do not reach.

Strict xfails name a source defect at file:line; plain tests pin behaviour that is correct
and untested.

  mxc_cancel.py:128-129   xfail  a prior QUARANTINE is replaced by STILL_RUNNING on record when the run is still running
  mxc_pins.py:60-63       xfail  a deeply nested pins file raises RecursionError past the PinError refusal
  mxc_pins.py:60-62       pin    a BOM-prefixed pins file is refused as unreadable, never read
  mxc_outcome.py:128      pin    a report exactly MAX_AGE old is still inside the window
  mxc_outcome.py:115-120  pin    identity comparison is exact: no trimming, no case folding

Every effect is a recording fake and every clock is scripted; no process, no MXC, no Win32.
"""

import itertools
from types import SimpleNamespace

import pytest

from archeus.node import mxc_cancel as cancel
from archeus.node import mxc_outcome as outcome
from archeus.node import mxc_pins as pins

EXECUTION = SimpleNamespace(id='exec-2170')
NOW = 1000
MAX_AGE = 60
EXEC = 'exec-7'
NONCE = 'nonce-a'
DIGEST = 'a' * 64


def _noop(*args):
    return None


def _issued(**change):
    binding = {'execution_id': EXEC, 'nonce': NONCE, 'digest': DIGEST,
               'now': NOW, 'max_age': MAX_AGE}
    binding.update(change)
    return binding


def _reported(**change):
    record = {'execution_id': EXEC, 'nonce': NONCE, 'payload_digest': DIGEST,
              'timestamp': NOW - 5, 'status': 'succeeded', 'workload_exit': 0}
    record.update(change)
    return record


# ── mxc_cancel: a prior quarantine on record ─────────────────────────────────

@pytest.mark.xfail(strict=True, reason='archeus/node/mxc_cancel.py:128-129 a prior '
                   'QUARANTINE is overwritten by STILL_RUNNING on record; only a fresh '
                   'verification may lift a quarantine')
def test_a_prior_quarantine_holds_when_the_run_is_still_running():
    store = {'verdict': cancel.QUARANTINE_UNVERIFIED}
    written = []

    def record(execution, verdict, facts):
        if verdict is None:                      # the read of what is already on record
            return store['verdict']
        store['verdict'] = verdict
        written.append(verdict)
        return verdict

    ticks = itertools.count(0.0, 0.001)          # bound not reached: the clock barely moves
    verdict = cancel.cancel(EXECUTION, _noop, _noop, lambda e, d: False, lambda e: True,
                            record, clock=lambda: next(ticks), wait_s=5.0)
    assert verdict == cancel.QUARANTINE_UNVERIFIED
    assert written == [cancel.QUARANTINE_UNVERIFIED]


# ── mxc_pins: refusals on a damaged file ─────────────────────────────────────

@pytest.mark.xfail(strict=True, reason='archeus/node/mxc_pins.py:60-63 json.loads recursion '
                   'error escapes the PinError refusal (only OSError and ValueError caught)')
def test_a_deeply_nested_pins_file_is_refused_as_unreadable(tmp_path, monkeypatch):
    damaged = tmp_path / 'mxc_pins.json'
    damaged.write_bytes(b'[' * 100000)
    monkeypatch.setattr(pins, 'PINS_FILE', str(damaged))
    raised = None
    try:
        pins.load()
    except Exception as err:                     # noqa: BLE001 - the type is the finding
        raised = err
    assert isinstance(raised, pins.PinError)


def test_a_bom_prefixed_pins_file_is_refused_as_unreadable_never_read(tmp_path, monkeypatch):
    with open(pins.PINS_FILE, 'rb') as f:
        committed = f.read()
    marked = tmp_path / 'mxc_pins.json'
    marked.write_bytes(b'\xef\xbb\xbf' + committed)
    monkeypatch.setattr(pins, 'PINS_FILE', str(marked))
    with pytest.raises(pins.PinError, match='cannot be read'):
        pins.load()


# ── mxc_outcome: the window edge and exact identity ──────────────────────────

def test_a_report_exactly_max_age_old_is_still_inside_the_window():
    record = _reported(timestamp=NOW - MAX_AGE)
    result = outcome.bind_outcome(0, lambda: record, _issued())
    assert result.state == outcome.SUCCEEDED


@pytest.mark.parametrize('change', [
    {'execution_id': EXEC + ' '},
    {'execution_id': EXEC.upper()},
    {'nonce': NONCE.upper()},
    {'nonce': NONCE + '\n'},
], ids=['id-trailing-space', 'id-case', 'nonce-case', 'nonce-newline'])
def test_identity_is_compared_exactly_never_trimmed_or_folded(change):
    result = outcome.bind_outcome(0, lambda: _reported(**change), _issued())
    assert result.state == outcome.OUTCOME_FORGED
