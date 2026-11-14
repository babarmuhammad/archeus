"""T-1479: uncovered refusal and close-helper branches of `archeus/core/pv20.py`
(`activate_pv20` guard block, `_remove_empty`, `_rollback`) that test_pv20_activate.py
and test_gaps3_core_pv20.py leave open. Every probe stops at a refusal or at a stubbed
close: no Core, broker, watchdog, registry or subprocess is started, and no real
ledger directory is created.
"""

import errno
import os
from types import SimpleNamespace

import pytest

from archeus.core import pv20

PARTS = ('identity_reader', 'terminate', 'engage_sentinel', 'start_host', 'win32', 'origin_api')
ARGS = ('authorize', 'plan', 'principal_of')


def _bindings(missing=None):
    return SimpleNamespace(**{p: None if p == missing else (lambda *a, **k: None) for p in PARTS})


@pytest.fixture
def activate(tmp_path, monkeypatch):
    monkeypatch.setattr(pv20, 'sys', SimpleNamespace(platform='win32'))

    def call(**over):
        args = dict(ledger_dir=tmp_path / 'ledger', sdk_root=tmp_path / 'sdk',
                    authorize=lambda eid, adapter: True, plan=lambda spec: None,
                    bindings=_bindings(), broker_options={}, principal_of=lambda evidence: None,
                    core_port=7337, core_identity=(900, 9000), enabled=True)
        args.update(over)
        return pv20.activate_pv20(**args)

    call.ledger = tmp_path / 'ledger'
    return call


@pytest.mark.parametrize('enabled', [1, False, None])
def test_the_enabled_switch_is_read_before_the_platform(activate, monkeypatch, enabled):
    """pv20.py:107-108 (`if enabled is not True`) comes before the platform check at 109
    and the binding check at 111. A truthy 1 is not the switch; on Linux, with no
    bindings, the answer is still activation_closed. Use `if not enabled` and 1 passes,
    and the platform or binding refusal would answer first."""
    monkeypatch.setattr(pv20, 'sys', SimpleNamespace(platform='linux'))
    with pytest.raises(pv20.ActivationRefused) as caught:
        activate(enabled=enabled, bindings=None)
    assert caught.value.reason == 'activation_closed'
    assert not activate.ledger.exists()


@pytest.mark.parametrize('part', PARTS + ARGS)
def test_a_missing_backend_part_is_refused_as_unavailable(activate, part):
    """pv20.py:111-115 (`all(callable(part) for part in (...))`): each of the six binding
    attributes and the three injected callables must be callable. One None in any of them
    refuses as backend_unavailable, and the ledger directory is never created."""
    over = {'bindings': _bindings(missing=part)} if part in PARTS else {part: None}
    with pytest.raises(pv20.ActivationRefused) as caught:
        activate(**over)
    assert caught.value.reason == 'backend_unavailable'
    assert not activate.ledger.exists()


@pytest.mark.parametrize('over', [
    {'core_port': True}, {'core_port': 65536}, {'core_port': '8080'},
    {'core_identity': (900, 9000, 1)}, {'core_identity': 'ab'}, {'core_identity': (0, 9000)},
    {'deadline_s': 0}, {'deadline_s': float('inf')}, {'deadline_s': True},
    {'poll_s': 0}, {'max_age_s': True},
], ids=['port-bool', 'port-too-high', 'port-str', 'identity-three', 'identity-str',
        'identity-zero', 'deadline-zero', 'deadline-inf', 'deadline-bool', 'poll-zero',
        'max-age-bool'])
def test_a_parameter_outside_its_type_or_range_is_invalid_parameters(activate, over):
    """pv20.py:116-121. bool is an int subclass, so True as a port, a float infinity or a
    zero interval must each be refused as a value, not accepted as a number. Drop any one
    `type(n) is int` / `0 < n < inf` clause and that row passes the guard."""
    with pytest.raises(pv20.ActivationRefused) as caught:
        activate(**over)
    assert caught.value.reason == 'invalid_parameters'
    assert not activate.ledger.exists()


def test_an_os_error_resolving_the_ledger_path_is_refused_with_its_cause(activate, monkeypatch):
    """pv20.py:122-125 (`except (TypeError, ValueError, OSError) as error: raise ... from
    error`). An OSError from realpath is refused as invalid_parameters with the original
    as __cause__, so the caller can see why. TypeError and ValueError are asserted in
    the existing gap files; OSError is the one that was not."""
    error = OSError('path unreadable')

    def boom(path):
        raise error

    monkeypatch.setattr(pv20.os.path, 'realpath', boom)
    with pytest.raises(pv20.ActivationRefused) as caught:
        activate()
    assert caught.value.reason == 'invalid_parameters'
    assert caught.value.__cause__ is error


def test_a_nul_in_the_resolved_ledger_path_is_refused(activate, monkeypatch):
    """pv20.py:126-127 (`if '\\0' in root`). Windows 3.12+ realpath returns a NUL path
    instead of raising, so the guard after it is the only refusal. Remove it and the NUL
    path flows into the claims and the ledger directory."""
    monkeypatch.setattr(pv20.os.path, 'realpath', lambda path: 'x\0y')
    with pytest.raises(pv20.ActivationRefused) as caught:
        activate()
    assert caught.value.reason == 'invalid_parameters'
    assert not activate.ledger.exists()


def test_remove_empty_deletes_an_empty_directory(tmp_path):
    """pv20.py:95-97 (`os.rmdir(root)`, the success path). The ordinary case: an empty
    directory is removed, not left behind by a rollback."""
    folder = tmp_path / 'empty'
    folder.mkdir()
    pv20._remove_empty(str(folder))
    assert not folder.exists()


@pytest.mark.parametrize('code', [errno.ENOTEMPTY, errno.EEXIST], ids=['not-empty', 'exists'])
def test_remove_empty_swallows_a_directory_a_racing_caller_still_uses(monkeypatch, tmp_path, code):
    """pv20.py:98-100 (`if error.errno not in (ENOTEMPTY, EEXIST): raise`). A directory
    that another caller just filled or created is not a rollback failure. Drop the tuple
    and a benign race raises during teardown."""
    def rmdir(path):
        raise OSError(code, 'busy')

    monkeypatch.setattr(pv20.os, 'rmdir', rmdir)
    pv20._remove_empty(str(tmp_path))


def test_remove_empty_reraises_any_other_failure(monkeypatch, tmp_path):
    """pv20.py:98-100, the other half: EACCES is a real failure to clean up and must reach
    the caller. Swallow every OSError and a locked directory looks removed."""
    def rmdir(path):
        raise OSError(errno.EACCES, 'denied')

    monkeypatch.setattr(pv20.os, 'rmdir', rmdir)
    with pytest.raises(OSError) as caught:
        pv20._remove_empty(str(tmp_path))
    assert caught.value.errno == errno.EACCES


def test_a_part_that_will_not_close_is_logged_once_and_never_raised(monkeypatch):
    """pv20.py:87-90 (`except Exception: log.exception('PV-20 rollback could not close a
    part')`). A rollback that meets a stuck part logs it once and carries on, so the
    original activation refusal, not the close error, is what the caller sees."""
    seen = []
    monkeypatch.setattr(pv20, 'log', SimpleNamespace(exception=seen.append))

    def stuck():
        raise RuntimeError('will not close')

    pv20._rollback(SimpleNamespace(close=stuck))
    assert seen == ['PV-20 rollback could not close a part']
