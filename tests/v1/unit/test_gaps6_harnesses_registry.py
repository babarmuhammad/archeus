"""T-1261: the uncovered branches of archeus/harnesses/registry.py lines 31-66
(the P9 gate on adapter admission), denial and fail-closed first.

Selected branches, with the source line each test is built to catch:
- 45  a real adapter is refused while the policy is a stub, whatever its id
- 36  only the singleton False admits: None, 0, '', objects and a missing attribute refuse
- 32  a subclass of FakeHarness is real even though it inherits id 'fake'; the exact class admits
- 62  an admitted real adapter is refused at lookup once a stub policy is swapped in
- 54  the policy is judged again at each registration; earlier entries survive
- 52  a non-HarnessAdapter with a fake-looking id is a TypeError, before admission
- 55  a duplicate id under a real policy refuses and keeps the first object
- 54  a duplicate real id under a stub policy is an admission refusal, not a duplicate error
- 61  an unknown id is a KeyError: no default adapter is synthesised, nothing is admitted
- 66  ids are sorted after failed admissions; listing neither bypasses lookup nor mutates policy

Rig: an in-memory HarnessAdapter subclass as the real adapter, FakeHarness as
the only fake, and policy objects that carry only `is_stub`. Nothing spawns a
process, opens a socket or reads the environment; no Windows-specific call.
"""

import pytest

from archeus.harnesses import base
from archeus.harnesses.fake import FakeHarness
from archeus.harnesses.registry import AdapterRegistry, PolicyStubError


class Real(base.HarnessAdapter):
    """A real adapter: a HarnessAdapter that is not FakeHarness."""

    def __init__(self, id):
        self.id = id


class Policy:
    def __init__(self, is_stub):
        self.is_stub = is_stub


class Unmarked:
    """A policy that never declared is_stub at all."""


REAL = Policy(False)
STUB = Policy(True)


def _registry(policy):
    return AdapterRegistry(policy)


def test_a_real_adapter_is_refused_under_a_stub_policy_even_with_id_fake():
    reg = _registry(STUB)
    with pytest.raises(PolicyStubError, match='policy is still a stub'):
        reg.register(Real('fake'))
    assert reg.ids() == []


def test_a_missing_is_stub_attribute_is_treated_as_a_stub():
    reg = _registry(Unmarked())
    with pytest.raises(PolicyStubError):
        reg.register(Real('r'))
    assert reg.ids() == []


@pytest.mark.parametrize('value', [None, 0, '', 'no', object(), True])
def test_only_the_singleton_false_admits_a_real_adapter(value):
    reg = _registry(Policy(value))
    with pytest.raises(PolicyStubError):
        reg.register(Real('r'))
    assert reg.ids() == []


def test_is_stub_false_admits_a_real_adapter():
    reg = _registry(REAL)
    adapter = Real('r')
    assert reg.register(adapter) is adapter
    assert reg.get('r') is adapter


class SubFake(FakeHarness):
    pass


def test_a_subclass_of_fake_harness_is_real_under_a_stub_policy():
    sub = SubFake()
    assert sub.id == 'fake'
    reg = _registry(STUB)
    with pytest.raises(PolicyStubError):
        reg.register(sub)
    assert reg.ids() == []


def test_the_exact_fake_harness_class_is_admitted_under_a_stub_policy():
    reg = _registry(STUB)
    fake = FakeHarness()
    assert reg.register(fake) is fake
    assert reg.get('fake') is fake


def test_an_admitted_real_adapter_is_refused_at_lookup_after_a_stub_swap():
    reg = _registry(Policy(False))
    reg.register(Real('r'))
    reg.policy = Policy(True)
    with pytest.raises(PolicyStubError):
        reg.get('r')
    assert reg.ids() == ['r']


def test_policy_changes_between_registrations_keep_earlier_entries():
    policy = Policy(False)
    reg = _registry(policy)
    first = reg.register(Real('a'))
    reg.policy = STUB
    with pytest.raises(PolicyStubError):
        reg.register(Real('b'))
    fake = reg.register(FakeHarness(id='f'))
    assert reg.ids() == ['a', 'f']
    assert fake.id == 'f'
    reg.policy = policy
    assert reg.get('a') is first


class Imposter:
    """Claims id 'fake' and nothing else: no adapter contract, no class identity."""
    id = 'fake'


def test_a_non_adapter_with_a_fake_looking_id_is_a_type_error_before_admission():
    reg = _registry(STUB)
    with pytest.raises(TypeError, match='does not implement the harness adapter contract'):
        reg.register(Imposter())
    assert reg.ids() == []


def test_a_duplicate_id_under_a_real_policy_keeps_the_first_object():
    reg = _registry(REAL)
    first = reg.register(Real('r'))
    with pytest.raises(ValueError, match="already registered"):
        reg.register(Real('r'))
    assert reg.get('r') is first
    assert reg.ids() == ['r']


def test_a_duplicate_real_id_under_a_stub_policy_is_refused_as_admission_not_duplicate():
    reg = _registry(REAL)
    first = reg.register(Real('r'))
    reg.policy = STUB
    with pytest.raises(PolicyStubError):
        reg.register(Real('r'))
    assert reg.ids() == ['r']
    reg.policy = REAL
    assert reg.get('r') is first


def test_an_unknown_id_is_a_key_error_and_nothing_is_synthesised():
    reg = _registry(STUB)
    reg.register(FakeHarness())
    with pytest.raises(KeyError):
        reg.get('nope')
    assert reg.ids() == ['fake']


def test_ids_are_sorted_after_failed_admissions_and_listing_never_bypasses_lookup():
    reg = _registry(REAL)
    reg.register(FakeHarness(id='zeta'))
    reg.register(FakeHarness(id='alpha'))
    reg.register(Real('mid'))
    reg.policy = STUB
    with pytest.raises(PolicyStubError):
        reg.register(Real('late'))
    assert reg.ids() == ['alpha', 'mid', 'zeta']
    assert reg.policy is STUB
    with pytest.raises(PolicyStubError):
        reg.get('mid')
    assert reg.get('zeta').id == 'zeta'
    assert reg.policy is STUB


_METHODS = ('discover', 'capabilities', 'default_account', 'authenticate', 'start', 'send',
            'pause', 'resume', 'stop', 'inspect', 'status', 'collect_result')


class Undeclared:
    """A policy object that never mentions `is_stub` at all (the P1 default: a stub)."""


class EqualButNotFalse:
    """`flag == False` is True while `flag is False` is not: the gate wants the singleton."""

    def __eq__(self, other):
        return other is False

    def __ne__(self, other):
        return other is not False

    def __hash__(self):
        return 0

    def __bool__(self):
        return True


class Impostor:
    """Claims `id = 'fake'` and nothing else: no contract, therefore not an adapter."""
    id = 'fake'


NotQuiteAdapter = type('NotQuiteAdapter', (), dict(
    {'id': 'claude_code'},
    **{name: (lambda self, *a, **k: None) for name in _METHODS if name != 'inspect'}))


def _real_policy():
    return Policy_r53(is_stub=False)


def _stub_policy():
    return Policy_r53(is_stub=True)


def test_a_real_adapter_claiming_id_fake_is_refused_when_the_policy_declares_nothing():
    """registry.py:45 with :36 — the id grants no exemption, and a policy that says
    nothing about `is_stub` is a stub. Refusal happens before any insertion."""
    reg = AdapterRegistry(Undeclared())
    impostor = Real_r53('fake')
    with pytest.raises(PolicyStubError, match='policy is still a stub') as seen:
        reg.register(impostor)
    assert "'fake'" in str(seen.value)          # :49 the refusal names what it refused
    assert reg.ids() == []                      # :57 nothing reached the dict
    assert impostor.calls == []                 # the gate never called the contract
    fake = reg.register(FakeHarness())          # same gate, same id: the exact class admits
    assert reg.get('fake') is fake


@pytest.mark.parametrize('flag', [None, 0, '', (), 1, 'False', object(), EqualButNotFalse()],
                         ids=['none', 'zero', 'empty-string', 'empty-tuple', 'one',
                              'string-false', 'object', 'equal-not-identical-false'])
def test_only_the_singleton_false_declares_a_real_policy(flag):
    """registry.py:36 — `getattr(policy, 'is_stub', True) is False` is an identity test:
    every other value, including one that compares equal to False, keeps the gate shut."""
    reg = AdapterRegistry(Policy_r53(is_stub=flag))
    adapter = Real_r53('claude_code')
    with pytest.raises(PolicyStubError, match='policy is still a stub'):
        reg.register(adapter)
    assert reg.ids() == [] and adapter.calls == []


def test_a_real_policy_admits_a_real_adapter_and_still_calls_nothing_on_it():
    """registry.py:36 with :45 — the control for the two probes above: the singleton
    False opens the gate, `register` returns the object it was handed (:58)."""
    reg = AdapterRegistry(_real_policy())
    adapter = Real_r53('claude_code')
    assert reg.register(adapter) is adapter
    assert reg.get('claude_code') is adapter
    assert reg.ids() == ['claude_code']
    assert adapter.calls == []                  # admission is a gate, not a launch


def test_a_subclass_of_the_fake_harness_is_refused_beside_the_class_it_inherited_from():
    """registry.py:32 — `type(adapter) is FakeHarness`: the inherited id 'fake' and the
    inherited methods do not help; the exact class, in the same registry, is admitted."""
    reg = AdapterRegistry(_stub_policy())
    fake = reg.register(FakeHarness())
    sub = SubFake_r53()
    assert sub.id == fake.id == 'fake'          # identical id, identical behaviour ...
    with pytest.raises(PolicyStubError, match='policy is still a stub'):
        reg.register(sub)                       # ... only the class identity differs
    assert reg.ids() == ['fake']
    assert reg.get('fake') is fake


def test_a_stub_swapped_in_after_admission_refuses_the_lookup_and_only_the_lookup():
    """registry.py:65 — the gate is re-checked on every lookup: the admitted real
    adapter is refused, while the fake in the same registry keeps answering and the
    refused object is neither dropped nor replaced."""
    reg = AdapterRegistry(_real_policy())
    real = reg.register(Real_r53('claude_code'))
    fake = reg.register(FakeHarness(id='fake'))
    reg.policy = _stub_policy()                 # the policy regressed after admission
    with pytest.raises(PolicyStubError, match='policy is still a stub'):
        reg.get('claude_code')
    assert reg.get('fake') is fake              # the recheck refuses real, not everything
    assert reg.ids() == ['claude_code', 'fake']     # state preserved, nothing evicted
    assert real.calls == []                     # a refused lookup never touches the adapter
    reg.policy = _real_policy()
    assert reg.get('claude_code') is real       # the same object, not a synthesised one


def test_a_duplicate_real_id_under_a_stub_policy_is_an_admission_refusal_not_a_duplicate():
    """registry.py:54 before :55 — with a real id already registered and the policy now
    a stub, the offered duplicate is refused as a real adapter; the duplicate branch is
    never reached and the stored object is untouched."""
    reg = AdapterRegistry(_real_policy())
    first = reg.register(Real_r53('claude_code'))
    reg.policy = _stub_policy()
    second = Real_r53('claude_code')
    with pytest.raises(PolicyStubError, match='policy is still a stub'):
        reg.register(second)                    # PolicyStubError, not ValueError
    assert reg.ids() == ['claude_code']
    assert second.calls == []
    reg.policy = _real_policy()
    assert reg.get('claude_code') is first      # the first object still owns the id


def test_a_policy_regressing_between_two_registrations_refuses_only_the_new_adapter():
    """registry.py:54 — `register` judges the policy again on every call: the adapter
    offered after the regression is refused while every earlier entry is preserved."""
    reg = AdapterRegistry(_real_policy())
    real = reg.register(Real_r53('a'))
    fake = reg.register(FakeHarness(id='f'))
    reg.policy = _stub_policy()
    late = Real_r53('b')
    with pytest.raises(PolicyStubError, match='policy is still a stub'):
        reg.register(late)
    assert reg.ids() == ['a', 'f']              # both admissions made earlier survive
    assert reg.register(FakeHarness(id='g')).id == 'g'   # fakes still enter under a stub
    assert reg.ids() == ['a', 'f', 'g']
    assert late.calls == [] and real.calls == []


def test_a_non_adapter_claiming_id_fake_is_a_type_error_before_the_gate_runs():
    """registry.py:52 — the contract test happens before `_admit`: under a stub policy
    the caller gets TypeError (not PolicyStubError), and under a real policy still
    TypeError; neither case inserts anything."""
    under_stub = AdapterRegistry(_stub_policy())
    with pytest.raises(TypeError, match='does not implement the harness adapter contract'):
        under_stub.register(Impostor())
    assert under_stub.ids() == []
    under_real = AdapterRegistry(_real_policy())
    with pytest.raises(TypeError, match='does not implement the harness adapter contract'):
        under_real.register(Impostor())
    assert under_real.ids() == []
    assert under_real.policy.is_stub is False   # the refusal changed nothing


def test_an_unknown_id_is_a_plain_key_error_that_synthesises_no_adapter():
    """registry.py:61 — an id nobody registered is a KeyError carrying that id, even
    while the policy is a stub: no default adapter is built just to be refused, and the
    id a registration refused stays unknown."""
    reg = AdapterRegistry(_stub_policy())
    fake = reg.register(FakeHarness())
    refused = Real_r53('claude_code')
    with pytest.raises(PolicyStubError):
        reg.register(refused)                   # the gate keeps it out at :54
    with pytest.raises(KeyError) as seen:
        reg.get('claude_code')                  # KeyError, not PolicyStubError
    assert seen.value.args == ('claude_code',)  # :61 raises KeyError(harness_id) itself
    with pytest.raises(KeyError):
        reg.get('nope')
    assert reg.ids() == ['fake'] and reg.get('fake') is fake
    assert refused.calls == []


def test_ids_stay_sorted_after_failed_admissions_and_never_bypass_the_lookup_recheck():
    """registry.py:69 with :65 — after three failed registrations (a stub refusal, a
    duplicate, a non-adapter) the listing is still the sorted keys, mutating it changes
    nothing, the policy is untouched, and `get` still re-runs the gate."""
    reg = AdapterRegistry(_real_policy())
    reg.register(FakeHarness(id='zeta'))
    reg.register(Real_r53('mid'))
    reg.register(FakeHarness(id='alpha'))
    stub = _stub_policy()
    reg.policy = stub
    with pytest.raises(PolicyStubError):
        reg.register(Real_r53('late'))              # failed admission 1: the gate
    with pytest.raises(ValueError, match='already registered'):
        reg.register(FakeHarness(id='alpha'))   # failed admission 2: the duplicate
    with pytest.raises(TypeError):
        reg.register(Impostor())                # failed admission 3: not an adapter
    assert reg.ids() == ['alpha', 'mid', 'zeta']         # :69 sorted keys, nothing half-added
    snapshot = reg.ids()
    snapshot.append('ghost')                    # the listing is a copy, not the dict
    assert reg.ids() == ['alpha', 'mid', 'zeta']
    assert reg.policy is stub                   # :69 never touches the policy
    with pytest.raises(PolicyStubError, match='policy is still a stub'):
        reg.get('mid')                          # listing it did not license looking it up
    assert reg.get('alpha').id == 'alpha'


def test_the_doubles_really_do_stand_and_fall_on_the_contract_the_gate_reads():
    """registry.py:52 — the gate's `isinstance` reads `base.HarnessAdapter`, so this
    file's double must genuinely implement that contract, and lose it on one method.
    Without this the TypeError probes above could pass for the wrong reason."""
    assert isinstance(Real_r53('x'), base.HarnessAdapter) is True
    assert isinstance(Impostor(), base.HarnessAdapter) is False
    assert isinstance(FakeHarness(), base.HarnessAdapter) is True
    assert isinstance(NotQuiteAdapter(), base.HarnessAdapter) is False
    with pytest.raises(TypeError, match='does not implement the harness adapter contract'):
        AdapterRegistry(_stub_policy()).register(NotQuiteAdapter())


class Real_r53:
    """A real adapter: it satisfies the HarnessAdapter contract and is not FakeHarness.

    Every contract method records that it was called, so a test can show that a
    refused adapter was never handed anything privileged (no `start`, no `send`).
    """

    def __init__(self, adapter_id):
        self.id = adapter_id
        self.calls = []

    def _touch(self, name):
        self.calls.append(name)
        return None

    def discover(self):
        return self._touch('discover')

    def capabilities(self, account):
        return self._touch('capabilities')

    def default_account(self):
        return self._touch('default_account')

    def authenticate(self, account):
        return self._touch('authenticate')

    def start(self, spec):
        return self._touch('start')

    def send(self, handle, message):
        return self._touch('send')

    def pause(self, handle):
        return self._touch('pause')

    def resume(self, spec, state):
        return self._touch('resume')

    def stop(self, handle, *, grace_s):
        return self._touch('stop')

    def inspect(self, handle, offset=0):
        return self._touch('inspect')

    def status(self, handle):
        return self._touch('status')

    def collect_result(self, handle):
        return self._touch('collect_result')


class SubFake_r53(FakeHarness):
    """Inherits `id = 'fake'` and every method of the fake: class identity still says real."""


class Policy_r53:
    """A policy double carrying exactly the attributes it is handed."""

    def __init__(self, **attrs):
        for name, value in attrs.items():
            setattr(self, name, value)
