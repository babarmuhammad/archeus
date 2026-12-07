"""fyq1032 (T-2550 second pass): strict xfail pins for the OWNER items.

Each test states the behaviour the Qwen review asks for. Each is strict and fails on
the current code for the reason in `raises=`; a fix that changes the contract must
flip the pin and the owner decides the contract first. Routes are driven with the
stand-in objects of tests/test_fyq989_step_up_lockout.py: no server, no network.
"""
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes
from archeus.core.application import authorization, commands, errors
from archeus.core.domain import guards

GRANT = {'starter': 'prn_u', 'device_id': 'dvc_u', 'scopes': ['observe'],
         'name': None, 'host_label': None}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class _Db:
    @contextmanager
    def read(self):
        yield None


def _req(body=None, *, scopes=('observe', 'control', 'approve', 'admin'), paired=False,
         peer='127.0.0.1', api=None, params=None):
    runs = []

    def run(fn, kw, actor_id=None, keyed=True):
        runs.append((fn, kw))
        return {'device_id': 'dvc_new', 'ok': True}

    principal = {'principal_id': 'prn_u', 'device_id': 'dvc_u', 'origin': 'local',
                 'paired': paired, 'scopes': list(scopes)}
    base = SimpleNamespace(db=_Db(), sse=SimpleNamespace(close_device=lambda d: None))
    return SimpleNamespace(body=body or {}, query={}, params=params or {},
                           headers={'Host': '127.0.0.1:8000'}, peer=peer, principal=principal,
                           run=run, runs=runs, proven=False, api=api or base)


# F1 (OWNER, p15 D10): a stranger's failed redemptions burn the owner's live code.
@pytest.mark.xfail(strict=True, raises=auth.PairingLocked, reason=(
    'OWNER: F1 pairing breaker is process-global, so 11 anonymous bad codes burn every '
    'live code and refuse redemption for 60 s. Pinned by tests/v1/integration/test_presence.py '
    'R4 and tests/v1/unit/test_api_origin.py. Recommendation: count failures per peer '
    '(a token bucket per address) and keep the global burn only as a cap on total work.'))
def test_f1_anonymous_bad_codes_do_not_burn_a_live_pairing_code():
    clock = Clock()
    codes = auth.PairingCodes(clock=clock)
    owner_code = codes.mint(GRANT)
    for _ in range(auth.PairingCodes.FAIL_LIMIT + 1):
        try:
            codes.redeem('not-a-code')
        except auth.PairingLocked:
            pass
    assert codes.redeem(owner_code) == GRANT


# F2 (OWNER, p15 D16): a second paired device may carry a different PIN.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'OWNER: F2 pair_redeem stores any PIN per device and never compares it with the PIN '
    'the principal already has, so step-up can become unpassable. Recommendation: refuse a '
    'new PIN that differs from the principal\'s paired PIN (or a null PIN once one exists), '
    'and verify per device.'))
def test_f2_a_second_pairing_with_another_pin_is_refused(monkeypatch):
    monkeypatch.setattr(authorization, 'paired_pin_hashes',
                        lambda conn, actor: [commands.hash_pin('111111')])
    grant_api = SimpleNamespace(pairing=SimpleNamespace(redeem=lambda code: GRANT),
                                db=_Db(), origin=SimpleNamespace(remote=()))
    req = _req({'code': 'c', 'platform': 'android', 'pin': '222222'}, api=grant_api)
    try:
        routes.pair_redeem(req)
    except (routes.Invalid, routes.Refused):
        return
    raise AssertionError('a second PIN was stored next to the first')


# F3 (OWNER-adjacent, guards.py / executions.py): the lockout counts on a prose substring.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'OWNER: F3 routes._with_step_up counts a wrong proof only when the reason text contains '
    '"step-up" (routes.py:1038). A guard that words its refusal differently is never counted. '
    'Recommendation: a typed refusal code from core/domain/guards.py and '
    'core/application/executions.py, which this card does not own.'))
def test_f3_a_wrong_proof_is_counted_whatever_the_refusal_words_say(monkeypatch):
    monkeypatch.setattr(authorization, 'pin_verdict', lambda db, actor, proof: False)
    monkeypatch.setattr(routes, '_device', lambda req: None)
    su = auth.StepUpFailures(clock=Clock())
    req = _req(paired=True)
    req.api = SimpleNamespace(step_up=su, db=_Db(), sse=None)

    def refuse(verdict):
        raise errors.GuardFailed('user_device', 'ARMED', 'ARMED', 'approve',
                                 guards.GuardResult('step_up', False, 'the proof is wrong'))
    for _ in range(auth.StepUpFailures.LIMIT):
        with pytest.raises(errors.GuardFailed):
            routes._with_step_up(req, '000000', refuse)
    assert su.locked('dvc_u')


# F5 (OWNER, resources.py): an enable probes the harness even when the account is enabled.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'OWNER: F5 set_account_state fires an outbound harness probe on every enabled=true body, '
    'before the write and without a key. Recommendation: probe only on a real disabled to '
    'enabled transition, inside the command, with an idempotency key.'))
def test_f5_enabling_an_enabled_account_does_not_probe_the_harness(monkeypatch):
    monkeypatch.setattr(routes.queries, 'get_account', lambda conn, aid: {
        'harness_id': 'h1', 'home_ref': None, 'enabled': True, 'version': 1})
    probes = []
    api = SimpleNamespace(db=_Db(), resources=SimpleNamespace(
        probe=lambda harness, home: probes.append(harness) or {'ok': True}))
    req = _req({'enabled': True}, api=api, params={'id': 'acc_1'})
    routes.set_account_state(req)
    assert probes == []


# F6 (OWNER, routes.py _loopback policy): a remote peer revokes a device.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'OWNER: F6 revoke_device is admin-scope with no loopback or step-up check, while '
    'pair_start and launch_code refuse non-loopback callers. Recommendation: pin revoke and '
    'the provider-terms, account-state and resource-policy writes to loopback, or require a '
    'step-up proof like rearm, and write down why registering is local-only.'))
def test_f6_a_remote_admin_token_cannot_revoke_another_device():
    req = _req(params={'id': 'dvc_other'}, peer='10.0.0.5')
    try:
        routes.revoke_device(req)
    except routes.Refused:
        return
    raise AssertionError('a non-loopback admin token revoked a device')


# F7 (OWNER, scopes contract): a control-scope client purges knowledge.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'OWNER: F7 forget with mode=purge and dry_run=false runs under control scope, the '
    'default scope of paired clients (auth.PAIR_SCOPES). The SPA forget flow relies on it '
    '(docs/architecture/testing-strategy.md:225, tests/v1/e2e/test_spa_forget.py). '
    'Recommendation: require admin for a real purge (dry runs stay open), and update the flow.'))
def test_f7_a_control_client_cannot_run_a_real_purge():
    req = _req({'selector': {'ids': ['kin_1']}, 'mode': 'purge', 'dry_run': False},
               scopes=('observe', 'control'))
    try:
        routes.forget_knowledge(req)
    except routes.Refused:
        return
    raise AssertionError('a control-scope client ran a real purge')


# F8 (defect, contract of redeem()): a pairing code is spent when its write fails.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'OWNER: F8 pair_redeem pops the code and never restores it when register_device fails '
    'before its commit (launch_redeem does, routes.py:256-257). A put-back that keeps the '
    'original expiry needs PairingCodes.redeem to return the (expires, grant) hit, which '
    'changes the redeem() contract pinned by tests/v1/unit/test_gaps27_api_routes_a.py. '
    'Recommendation: add take() returning the hit, call put_back(code, hit) on BaseException '
    'except FutureTimeout, as launch_redeem does.'))
def test_f8_a_failed_pairing_write_puts_the_code_back():
    puts = []
    pairing = SimpleNamespace(redeem=lambda code: GRANT,
                              put_back=lambda code, hit: puts.append(code))
    req = _req({'code': 'c', 'platform': 'web'},
               api=SimpleNamespace(pairing=pairing, db=_Db(), origin=SimpleNamespace(remote=())))

    def busy(fn, kw, actor_id=None, keyed=True):
        raise RuntimeError('writer busy')
    req.run = busy
    with pytest.raises(RuntimeError):
        routes.pair_redeem(req)
    assert puts == ['c']


# F9 (OWNER, automation caps): the escalation caps have no ceiling.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'OWNER: F9 create_automation forwards max_depth and rate_limit with no ceiling in the '
    'route, the schema or the entity (only >= 1). Recommendation: clamp both at the route to '
    'the values the P14 design allows, and add minimum/maximum to the schema.'))
def test_f9_an_automation_cannot_ask_for_an_unbounded_fan_out():
    req = _req({'name': 'n', 'trigger': {}, 'template': {}, 'max_depth': 10 ** 9,
                'rate_limit': 10 ** 9})
    try:
        routes.create_automation(req)
    except routes.Invalid:
        return
    raise AssertionError('an automation with a 10^9 cap was accepted')


# F11 (OWNER, optimistic concurrency): a write without expected_version runs unchecked.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'OWNER: F11 set_account_state forwards expected_version only when the client sends it, '
    'so the lost-update guard is opt-in. Recommendation: make expected_version required on '
    'the money and legal writes (schema required), as the design of the decision writes says.'))
def test_f11_a_money_write_without_expected_version_is_refused(monkeypatch):
    monkeypatch.setattr(routes.queries, 'get_account', lambda conn, aid: {
        'harness_id': 'h1', 'home_ref': None, 'enabled': True, 'version': 1})
    api = SimpleNamespace(db=_Db(), resources=SimpleNamespace(probe=lambda h, r: None))
    req = _req({'enabled': False}, api=api, params={'id': 'acc_1'})
    try:
        routes.set_account_state(req)
    except routes.Invalid:
        return
    raise AssertionError('an account write without expected_version ran unchecked')
