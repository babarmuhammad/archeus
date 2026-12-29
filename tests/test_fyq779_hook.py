"""T-9350 F5: a mailbox listing that runs out of time is reported as a timeout, not as too large."""

import os

import pytest

from archeus.harnesses import hook


def test_a_slow_mailbox_listing_is_reported_as_a_timeout_not_as_too_large(tmp_path, monkeypatch):
    box = str(tmp_path / 'box')
    hook._mailbox(box)
    open(os.path.join(box, '1.req'), 'w').close()
    clock = iter([0.0, 0.0] + [100.0] * 50)      # the deadline, the loop's check, then late
    monkeypatch.setattr(hook.time, 'monotonic', lambda: next(clock))
    with pytest.raises(OSError) as err:
        hook._reserve(box, {'a': 1})
    assert 'too large' not in str(err.value)
    assert 'timed out' in str(err.value)
