"""An account registered before its login was made is checked again, not stuck."""
from archeus.core import engine, ports, runtime
from archeus.harnesses.fake import FakeCaller
from v1.judge.http import TempCore, request


def test_a_login_made_after_adding_is_found_by_checking_again(archeus_home):
    caller = FakeCaller('other', auth_ok=False)
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), callers=[caller])).start()
    try:
        def post(path, body):
            r = request(tc.base_url, 'POST', path, body=body, token=tc.token)
            return r.status, r.json()
        status, a = post('/v1/accounts', {'harness_id': 'other', 'label': 'mine',
                                          'auth_kind': 'subscription_oauth',
                                          'idempotency_key': 'add-1'})
        assert (status, a['health']) == (200, 'UNAUTHENTICATED'), a
        state = '/v1/accounts/%s/state' % a['id']
        status, still = post(state, {'enabled': True, 'idempotency_key': 'check-1'})
        assert (status, still['health']) == (200, 'UNAUTHENTICATED'), still
        caller.auth_ok = True
        status, found = post(state, {'enabled': True, 'idempotency_key': 'check-2'})
        assert (status, found['health']) == (200, 'AVAILABLE'), found
    finally:
        tc.stop(kill=True)
