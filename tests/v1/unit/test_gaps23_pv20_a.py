"""T-1718: refusal branches of `archeus/core/pv20.py` `activate_pv20` that the existing
suites leave open: a bool or float inside `core_identity`, a float or negative
`core_port`, and an infinite or bool `poll_s` / `max_age_s`. Every probe stops in the
guard block before any native part is built, so no Core, broker, watchdog or ledger
directory is created. Already pinned elsewhere and not repeated: bindings=None,
authorize=None, core_port=0, core_identity=(900, 0), max_age_s=nan
(test_pv20_activate.py::test_refusal_changes_nothing), and the port-bool, port-str,
identity-str and deadline rows of test_gaps14_core_pv20_a.py.
"""

from types import SimpleNamespace

import pytest

from archeus.core import pv20

PARTS = ('identity_reader', 'terminate', 'engage_sentinel', 'start_host', 'win32', 'origin_api')


@pytest.fixture
def activate(tmp_path, monkeypatch):
    monkeypatch.setattr(pv20, 'sys', SimpleNamespace(platform='win32'))
    bindings = SimpleNamespace(**{p: (lambda *a, **k: None) for p in PARTS})

    def call(**over):
        args = dict(ledger_dir=tmp_path / 'ledger', sdk_root=tmp_path / 'sdk',
                    authorize=lambda eid, adapter: True, plan=lambda spec: None,
                    bindings=bindings, broker_options={}, principal_of=lambda evidence: None,
                    core_port=7337, core_identity=(900, 9000), enabled=True)
        args.update(over)
        return pv20.activate_pv20(**args)

    call.ledger = tmp_path / 'ledger'
    return call


@pytest.mark.parametrize('identity', [
    (True, 9000), (900, True), (900.0, 9000), (900, 9000.0), (900, float('inf')),
], ids=['pid-bool', 'start-bool', 'pid-float', 'start-float', 'start-inf'])
def test_a_bool_or_float_in_the_core_identity_is_invalid_parameters(activate, identity):
    """pv20.py:117-118 (`type(n) is int and n > 0` for each identity element). bool and
    float both pass a bare `isinstance(n, int)` or `> 0` test, so each must be refused by
    the exact type check. The identity names the Core process the watchdog kills on a
    deadline; a float there would be compared as a number the OS never issued."""
    with pytest.raises(pv20.ActivationRefused) as caught:
        activate(core_identity=identity)
    assert caught.value.reason == 'invalid_parameters'
    assert not activate.ledger.exists()


@pytest.mark.parametrize('port', [7337.0, -1], ids=['float', 'negative'])
def test_a_float_or_negative_core_port_is_invalid_parameters(activate, port):
    """pv20.py:116 (`type(core_port) is int and 0 < core_port < 65536`). 7337.0 equals the
    real port as a number but is not a port: it would miss the `ports` claim set and the
    loopback bind. A negative value fails the lower bound."""
    with pytest.raises(pv20.ActivationRefused) as caught:
        activate(core_port=port)
    assert caught.value.reason == 'invalid_parameters'
    assert not activate.ledger.exists()


@pytest.mark.parametrize('over', [
    {'poll_s': float('inf')}, {'poll_s': True}, {'max_age_s': float('inf')},
    {'deadline_s': -1},
], ids=['poll-inf', 'poll-bool', 'max-age-inf', 'deadline-negative'])
def test_an_infinite_bool_or_negative_interval_is_invalid_parameters(activate, over):
    """pv20.py:119-120 (`type(n) in (int, float) and 0 < n < inf` for deadline_s, poll_s,
    max_age_s). The infinite interval is the case the nan row above does not reach: nan
    fails every comparison, inf passes `> 0` and would only be stopped by the `< inf`
    clause. Each row is refused before a watchdog exists."""
    with pytest.raises(pv20.ActivationRefused) as caught:
        activate(**over)
    assert caught.value.reason == 'invalid_parameters'
    assert not activate.ledger.exists()
