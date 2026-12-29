"""archeus/node/mxc_schema.py (the policy checker's refusals and its ECMA/number rules),
archeus/node/mxc_context.py (the limit reader and the child's pump and cancel),
archeus/node/mxc_boundary.py (profile reservation, residue, grants, the launch refusals) and
archeus/node/mxc.py (the compiled policy's refusals). The launcher, the pump's launch and the
native transport are fakes; nothing starts a process. A strict xfail marks a real gap."""

import os
import threading
import time
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.node import mxc, mxc_boundary, mxc_context, mxc_ledger, mxc_schema
from archeus.node.isolation import IsolationUnavailable

EID = ids.new_id('execution')
DIGEST = 'a' * 64


# ── mxc_schema: the checker's refusals ──


@pytest.mark.parametrize('schema,value', [
    ({'enum': [1]}, 1.0),
    ({'const': 2}, 2.0),
], ids=['enum-int-vs-float', 'const-int-vs-float'])
def test_a_json_number_equal_as_a_whole_number_matches_enum_and_const(schema, value):
    assert mxc_schema.validator(schema)(value) is True


def test_a_boolean_is_never_an_enum_member_for_the_number_one():
    assert mxc_schema.validator({'enum': [1]})(True) is False


def test_a_non_finite_number_never_validates_even_against_an_empty_schema():
    assert mxc_schema.validator({})(float('nan')) is False
    assert mxc_schema.validator({})(float('inf')) is False


def test_a_reference_to_a_missing_definition_refuses_the_value_and_does_not_pass_it():
    check = mxc_schema.validator({'$ref': '#/definitions/nope', 'definitions': {}})
    assert check(True) is False


def test_a_keyword_the_checker_does_not_implement_refuses_the_schema_up_front():
    with pytest.raises(mxc_schema.SchemaError, match='not implemented: if'):
        mxc_schema.validator({'if': {}})


def test_a_tuple_form_items_schema_is_refused_up_front():
    with pytest.raises(mxc_schema.SchemaError):
        mxc_schema.validator({'items': [{}]})


@pytest.mark.xfail(strict=True, reason="gap: archeus/node/mxc_schema.py:139-146 the depth limit "
                   "is applied only while the checker descends; a true subschema returns before "
                   "the nested value is read, so a 70-deep value passes an empty schema")
def test_a_value_nested_past_the_checker_depth_is_refused_not_read():
    deep = []
    for _ in range(70):
        deep = [deep]
    assert mxc_schema.validator({})(deep) is False


def test_the_pattern_dollar_does_not_match_before_a_final_newline():
    check = mxc_schema.validator({'pattern': '^a$'})
    assert check('a') is True
    assert check('a\n') is False


def test_unique_items_treats_one_and_one_point_zero_as_the_same_value():
    assert mxc_schema.validator({'uniqueItems': True})([1, 1.0]) is False


def test_one_of_needs_exactly_one_matching_branch():
    check = mxc_schema.validator({'oneOf': [{'type': 'integer'}, {'minimum': 0}]})
    assert check(5) is False
    assert check('x') is True       # minimum does not apply to a string: one branch matches


def test_additional_properties_false_refuses_an_extra_key_and_a_missing_required_key():
    check = mxc_schema.validator({'properties': {'a': {}}, 'required': ['a'],
                                  'additionalProperties': False})
    assert check({'a': 1}) is True
    assert check({'a': 1, 'b': 2}) is False
    assert check({}) is False


def test_a_boolean_is_not_an_integer_for_the_type_keyword():
    assert mxc_schema.validator({'type': 'integer'})(True) is False
    assert mxc_schema.validator({'type': ['integer', 'null']})(None) is True


# ── mxc_context: the limits the launch reads, and the child's pump ──


def _context(limits):
    ctx = mxc_context.MxcIsolationContext.__new__(mxc_context.MxcIsolationContext)
    ctx.request = SimpleNamespace(limits=limits)
    return ctx


@pytest.mark.parametrize('timeout', [0, -1, float('nan'), float('inf'), True, '5'],
                         ids=['zero', 'negative', 'nan', 'inf', 'bool', 'text'])
def test_a_timeout_that_is_not_a_finite_positive_number_is_refused(timeout):
    with pytest.raises(ValueError):
        _context({'timeout_s': timeout})._limits()


def test_a_timeout_in_seconds_becomes_whole_milliseconds_for_the_launch():
    assert _context({'timeout_s': 2.5})._limits() == {'transport': {
        'output_limit': mxc_context.STREAM_BYTES}, 'timeout_ms': 2500}


@pytest.mark.xfail(strict=True, reason="gap: archeus/node/mxc_context.py:97 output_bytes is "
                   "passed to the transport unchecked, while timeout_s is checked; a bool or a "
                   "non-positive value reaches the transport (its consumer is unbuilt)")
def test_an_output_limit_that_is_not_a_positive_int_is_refused():
    with pytest.raises(ValueError):
        _context({'output_bytes': 0})._limits()


class FakeProcess:
    def attach(self, write, read):
        self.write, self.read = write, read


class FakeLaunch:
    pid = 4242

    def __init__(self, wait=None):
        self.process, self.cancels, self.stop_reason = FakeProcess(), [], None
        self._wait = wait or (lambda cancelled: 0)

    def wait(self, cancelled):
        return self._wait(cancelled)

    def cancel(self, reason):
        self.cancels.append(reason)
        return 'ended'


def _paths(tmp_path):
    (tmp_path / 'prompt').write_bytes(b'')
    return SimpleNamespace(prompt=str(tmp_path / 'prompt'), stream=str(tmp_path / 'stream'))


def test_a_pump_that_raises_ends_the_launch_with_a_non_clean_exit(tmp_path):
    def boom(cancelled):
        raise OSError('pipe broke')
    launch = FakeLaunch(boom)
    child = mxc_context.MxcChild(launch, _paths(tmp_path))
    child.start()
    assert child.wait(5) == 1
    assert isinstance(child.fault, OSError)
    assert launch.cancels == ['the pump failed: OSError']


def test_a_stop_of_cores_records_its_first_reason_and_the_launch_ends_with_it(tmp_path):
    def until_stopped(cancelled):
        while not cancelled():
            time.sleep(0.005)
        return 3
    launch = FakeLaunch(until_stopped)
    child = mxc_context.MxcChild(launch, _paths(tmp_path))
    child.start()
    child.cancel('user stop')
    child.cancel('a later reason')
    assert child.wait(5) == 3
    assert child.reason == 'user stop' and launch.stop_reason == 'user stop'
    assert set(launch.cancels) == {'user stop'}


def test_a_stream_that_takes_no_bytes_is_an_error_not_a_silent_drop(tmp_path):
    child = mxc_context.MxcChild(FakeLaunch(), _paths(tmp_path))

    class Stuck:
        def write(self, view):
            return 0
    child._out = Stuck()
    with pytest.raises(OSError, match='took no bytes'):
        child._write('out', b'data')


# ── mxc_boundary: reservation, residue, grants and the refused launches ──


def _boundary(tmp_path, **over):
    ledger = mxc_ledger.Ledger(tmp_path / 'ledger')
    args = dict(ledger=ledger, clock=lambda: 1.0)
    args.update(over)
    return mxc_boundary.MxcBoundary(**args), ledger


def test_the_native_run_is_refused_while_its_switch_is_off(tmp_path):
    boundary, _ = _boundary(tmp_path, schema_validator=lambda raw: True)
    assert boundary.available() is False


def test_a_new_process_generation_is_refused_while_an_earlier_one_has_no_completion(tmp_path):
    boundary, ledger = _boundary(tmp_path)
    ledger.append(mxc_ledger.journal_name(EID, 1), 'intent', requested_policy_digest=DIGEST,
                  planned=[], applied=[], observed={})
    with pytest.raises(IsolationUnavailable) as err:
        boundary.create_profile(EID)
    assert err.value.reason == 'generation_unresolved'


def test_a_profile_that_is_created_and_deleted_leaves_a_residue_line_and_no_reservation(tmp_path):
    boundary, ledger = _boundary(tmp_path)
    boundary.create_profile(EID)
    assert boundary.profile_exists(EID) is True
    boundary.delete_profile(EID)
    assert boundary.profile_exists(EID) is False
    residue = (tmp_path / 'ledger' / mxc_boundary.RESIDUE).read_text(encoding='utf-8')
    assert 'MXC-R10' in residue and EID in residue


def test_a_grant_for_an_unknown_identity_or_an_access_class_outside_rw_and_rx_is_refused(
        tmp_path):
    boundary, _ = _boundary(tmp_path)
    boundary.create_profile(EID)
    sid = boundary.derive_sid(EID)
    assert boundary.grant_established(str(tmp_path), 'S-1-5-18', 'rw') is False
    assert boundary.grant_established(str(tmp_path), sid, 'x') is False


def test_a_launch_for_an_unreserved_profile_is_refused_before_anything_starts(tmp_path):
    boundary, _ = _boundary(tmp_path)
    with pytest.raises(IsolationUnavailable) as err:
        boundary.launch_confined(['x'], cwd=str(tmp_path), env={}, profile='archeus.exec.nope',
                                 job=None, timeout=5, stdin_path='i', out_path='o')
    assert err.value.reason == 'profile_unknown'


@pytest.mark.parametrize('timeout', [0, -2, float('inf'), True], ids=['zero', 'negative', 'inf',
                                                                    'bool'])
def test_a_confined_launch_whose_deadline_is_not_positive_and_finite_is_refused(tmp_path,
                                                                                timeout):
    boundary, _ = _boundary(tmp_path)
    with pytest.raises(IsolationUnavailable) as err:
        boundary.launch_confined(['x'], cwd=str(tmp_path), env={}, profile='p', job=None,
                                 timeout=timeout, stdin_path='i', out_path='o')
    assert err.value.reason == 'mxc_timeout'


# ── mxc: the compiled policy and its refusals ──


def _env(root):
    return {'SYSTEMROOT': str(root), 'LOCALAPPDATA': str(root)}


def _policy(tmp_path, **over):
    ws = tmp_path / 'ws'
    ws.mkdir(exist_ok=True)
    args = dict(workspace=str(ws), cwd=str(ws), command_line='run', env=_env(tmp_path),
                timeout_ms=1000)
    args.update(over)
    return mxc.compile_policy(**args)


def test_a_compiled_policy_passes_its_own_validation(tmp_path):
    mxc.validate_policy(_policy(tmp_path))


@pytest.mark.parametrize('over', [
    {'proxy_url': 'http://10.0.0.5:8080'},
    {'proxy_url': 'http://127.0.0.1:0'},
    {'proxy_url': 'http://user:pw@127.0.0.1:8080'},
    {'proxy_url': 'https://127.0.0.1:8080'},
    {'egress': 'allow'},
], ids=['non-loopback', 'port-zero', 'userinfo', 'https', 'egress-allowed'])
def test_a_proxy_or_egress_that_is_not_the_reviewed_shape_is_refused(tmp_path, over):
    with pytest.raises(mxc.MxcUnavailable):
        _policy(tmp_path, **over)


def test_an_environment_without_system_root_or_with_a_key_holding_equals_is_refused(tmp_path):
    with pytest.raises(mxc.MxcUnavailable):
        _policy(tmp_path, env={'LOCALAPPDATA': str(tmp_path)})
    with pytest.raises(mxc.MxcUnavailable):
        _policy(tmp_path, env=dict(_env(tmp_path), **{'A=B': 'x'}))


def test_a_policy_mutated_after_compile_to_keep_its_profile_is_refused_by_validation(tmp_path):
    policy = _policy(tmp_path)
    policy.raw['lifecycle']['preservePolicy'] = True
    with pytest.raises(mxc.MxcUnavailable):
        mxc.validate_policy(policy)


@pytest.mark.parametrize('timeout', [0, True, -1], ids=['zero', 'bool', 'negative'])
def test_a_process_timeout_that_is_not_a_positive_int_is_refused_by_validation(tmp_path, timeout):
    policy = _policy(tmp_path)
    policy.raw['process']['timeout'] = timeout
    with pytest.raises(mxc.MxcUnavailable):
        mxc.validate_policy(policy)


def test_an_environment_with_the_same_name_in_two_cases_is_refused_by_validation(tmp_path):
    policy = _policy(tmp_path)
    policy.raw['process']['env'] = policy.raw['process']['env'] + ['systemroot=x']
    with pytest.raises(mxc.MxcUnavailable):
        mxc.validate_policy(policy)


def test_a_working_directory_outside_every_grant_is_refused_by_validation(tmp_path):
    policy = _policy(tmp_path)
    outside = tmp_path / 'outside'
    outside.mkdir()
    policy.raw['process']['cwd'] = mxc._path(str(outside))
    with pytest.raises(mxc.MxcUnavailable):
        mxc.validate_policy(policy)


def test_a_writable_grant_that_covers_a_denied_path_is_refused_by_validation(tmp_path):
    ws = tmp_path / 'ws'
    secret = ws / 'secret'
    secret.mkdir(parents=True)
    with pytest.raises(mxc.MxcUnavailable):
        mxc.compile_policy(workspace=str(ws), denied=[str(secret)], cwd=str(ws),
                           command_line='run', env=_env(tmp_path), timeout_ms=1000)


def test_a_grant_holding_an_alias_is_refused_by_the_scan(tmp_path, monkeypatch):
    ws = tmp_path / 'ws'
    ws.mkdir()
    real = os.lstat

    def alias(path, *a, **k):
        info = real(path, *a, **k)
        if os.fspath(path) == str(ws):
            return os.stat_result((0o120777,) + tuple(info)[1:])
        return info
    monkeypatch.setattr(mxc.os, 'lstat', alias)
    with pytest.raises(mxc.MxcUnavailable):
        mxc.scan_grant(str(ws))


def test_a_relative_policy_path_is_refused_before_anything_is_read():
    with pytest.raises(mxc.MxcUnavailable):
        mxc._path('relative/dir')
