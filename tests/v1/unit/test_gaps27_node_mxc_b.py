"""P20 T-2121 probes over the MXC node modules: schema, context, cancel, outcome.

Probes (file:line of the code under test):

  mxc_schema.py:66-77    open defect (xfail)  deep untrusted value under enum/const raises
                                              RecursionError instead of refusing
  mxc_context.py:108-119 open defect (xfail)  establish runs before timeout_s is validated;
                                              a refused timeout leaves an established
                                              launch with no release
  mxc_context.py:137     open defect (xfail)  raw boundary exception text reaches
                                              SpawnFailed, then the registry line
                                              (isolation.py:864, local.py:946)
  mxc_outcome.py:131-134 pass                 only the two status words bind an outcome;
                                              every other status is unverified
  mxc_outcome.py:57-69   pass                 each shape maps to exactly one named state
  mxc_outcome.py:83-134  pass                 the fixed reason text never echoes the
                                              report's own (secret-shaped) identity

mxc_cancel.py is covered by test_mxc_cancel.py, test_gaps11_node_mxc_cancel_a.py and
test_pins_node_mxc_cancel.py; no new in-process gap was found, so no probe here.
origin_windows.py was read only: its pure helpers are covered by
test_pins_node_origin_windows.py and test_gaps18_node_origin_windows_e.py.

In-memory only: fake authority and fake boundary, no subprocess, no Windows API.
Secret-shaped and home-path strings are assembled at runtime.
"""

from types import SimpleNamespace

import pytest

from archeus.harnesses import base
from archeus.node import mxc_context, mxc_outcome, mxc_schema

HOME = 'C:' + '/Users/' + 'tester' + '/.claude'
SECRET = 'sk-' + 'ant-' + 'x' * 20


def _nested_list(depth):
    value = []
    for _ in range(depth):
        value = [value]
    return value


# ── mxc_schema.py:66-77 — deep values under enum/const ──

@pytest.mark.xfail(strict=True, reason=(
    'mxc_schema.py:66-77 _plain/_same recurse without a depth bound, so a deep untrusted '
    'value under enum or const raises RecursionError instead of refusing'))
@pytest.mark.parametrize('schema', [{'enum': ['a']}, {'const': 1}])
def test_deep_untrusted_value_is_refused_not_a_recursion_error(schema):
    assert mxc_schema.validator(schema)(_nested_list(5000)) is False


# ── mxc_context.py — establish before the timeout is validated ──

def _context(limits, *, boundary=None):
    established, released = [], []

    def establish(request, paths):
        established.append(request.execution_id)
        return SimpleNamespace(profile='p', execution_id=request.execution_id)

    authority = SimpleNamespace(
        establish=establish,
        teardown=lambda execution_id, *, reason='': released.append(execution_id),
        boundary=boundary or _Boundary(),
        held_job=lambda execution_id: None,
        _save=lambda rec: None, _live={}, children={})
    request = SimpleNamespace(execution_id='e1', process_seq=1, limits=limits)
    return mxc_context.MxcIsolationContext(authority, request), established, released


class _Boundary:
    def __init__(self, error=None):
        self.calls, self.error = [], error

    def launch(self, argv, **kwargs):
        self.calls.append(argv)
        if self.error is not None:
            raise self.error
        raise AssertionError('no probe here reaches a successful launch')


@pytest.mark.xfail(strict=True, reason=(
    'mxc_context.py:111 establish runs before mxc_context.py:103-105 validates timeout_s; '
    'a refused timeout leaves the establishment with no release'))
@pytest.mark.parametrize('timeout', [0, -1.0, float('nan')])
def test_a_refused_timeout_leaves_no_established_launch_behind(timeout):
    ctx, established, released = _context({'timeout_s': timeout})
    with pytest.raises(base.SpawnFailed):
        ctx.launch(['x'], cwd='.', env={}, paths=None)
    assert set(established) <= set(released)


@pytest.mark.xfail(strict=True, reason=(
    'mxc_context.py:137 the boundary exception text is put raw into SpawnFailed, which '
    'isolation.py:864 and local.py:946 write to the registry unredacted'))
def test_boundary_exception_text_with_a_home_path_stays_out_of_the_spawn_failure():
    boundary = _Boundary(error=RuntimeError('cannot open ' + HOME + '/state.json'))
    ctx, _, _ = _context({}, boundary=boundary)
    with pytest.raises(base.SpawnFailed) as caught:
        ctx.launch(['x'], cwd='.', env={}, paths=None)
    assert HOME not in str(caught.value)


# ── mxc_outcome.py — mapping and fixed reasons (passing pins) ──

def _expected():
    return {'execution_id': 'e1', 'nonce': 'n1', 'digest': 'a' * 64, 'now': 100.0,
            'max_age': 60}


def _record(**changes):
    rec = {'execution_id': 'e1', 'nonce': 'n1', 'payload_digest': 'a' * 64,
           'timestamp': 99.0, 'status': 'succeeded', 'workload_exit': 0}
    rec.update(changes)
    return rec


@pytest.mark.parametrize('status', ['SUCCEEDED', 'ok', '', 'succeeded ', 'Failed',
                                    'succeeded\x00'])
def test_a_status_other_than_the_two_words_is_unverified(status):
    out = mxc_outcome.bind_outcome(0, lambda: _record(status=status), _expected())
    assert out.state == mxc_outcome.OUTCOME_UNVERIFIED


def test_each_shape_maps_to_exactly_one_named_state():
    cases = {
        mxc_outcome.SUCCEEDED: _record(),
        mxc_outcome.WORKLOAD_FAILED: _record(status='failed', workload_exit=2),
        mxc_outcome.OUTCOME_UNVERIFIED: _record(status='failed', workload_exit=0),
    }
    for want, record in cases.items():
        out = mxc_outcome.bind_outcome(0, lambda r=record: r, _expected())
        assert out.state == want
        assert out.state in mxc_outcome.STATES


def test_a_forged_identity_reason_never_echoes_the_secret_shaped_report_value():
    out = mxc_outcome.bind_outcome(
        0, lambda: _record(execution_id='e-' + SECRET), _expected())
    assert out.state == mxc_outcome.OUTCOME_FORGED
    assert SECRET not in out.reason
    assert SECRET not in repr(out)
