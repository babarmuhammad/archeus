"""T-2173: probes for `archeus/node/mxc_context.py`, `mxc_resources.py` and `mxc_schema.py`.

Strict xfails name the source line whose behaviour disagrees with the premise. Plain tests pin
correct behaviour that no other file pins. Fakes only: no process is started, no path is opened.

Confirmed defects (strict xfail):
  test_a_finite_timeout_whose_milliseconds_overflow_is_a_spawn_failure  mxc_context.py:111-113
  test_pattern_classes_are_ascii_as_json_schema_defines_them[d]          mxc_schema.py:134
  test_pattern_classes_are_ascii_as_json_schema_defines_them[w]          mxc_schema.py:134
  test_case_variants_of_one_windows_path_are_a_duplicate_grant          mxc_resources.py:78-79
  test_the_default_limits_bound_the_whole_stream_to_stream_bytes         mxc_context.py:97-99

Passing pins:
  test_a_boolean_timeout_is_refused_before_any_launch_is_established    mxc_context.py:103
  test_an_output_bound_replaces_the_stream_default_and_invents_no_total  mxc_context.py:97-98
  test_a_pattern_matches_ascii_digits_and_word_characters                mxc_schema.py:134
  test_a_ref_applies_beside_its_sibling_keywords                         mxc_schema.py:98-103
  test_one_of_refuses_a_value_that_two_branches_accept                   mxc_schema.py:112-113
  test_an_empty_enum_refuses_every_value                                 mxc_schema.py:104

Owner questions, not tested here: sub-millisecond timeout_s truncates to a zero deadline
(mxc_context.py:105, pinned by test_gaps15_node_mxc_context_a.py); `type: integer` refuses 1.0
while enum treats it as 1 (mxc_schema.py:52-53, no real caller builds such a value); an invalid
pattern fails at match time, not at build (mxc_schema.py:134); annotation-only keywords such as
readOnly or deprecated refuse the whole schema (mxc_schema.py:13-14).
"""

from types import SimpleNamespace

import pytest

from archeus.harnesses import base
from archeus.node import mxc_native
from archeus.node.mxc_context import MxcIsolationContext, STREAM_BYTES
from archeus.node.mxc_resources import ResourceRecordError, build_record
from archeus.node.mxc_schema import validator


class _Authority:
    """Counts establishments; the probes must never reach one."""

    def __init__(self):
        self.established = 0
        self.boundary = None

    def establish(self, request, paths):
        self.established += 1
        raise RuntimeError('established')


def _context(limits, authority=None):
    ctx = MxcIsolationContext.__new__(MxcIsolationContext)
    ctx.request = SimpleNamespace(limits=limits, process_seq=1)
    ctx.authority = authority or _Authority()
    return ctx


def _launch_outcome(ctx):
    try:
        ctx.launch(['worker'], cwd='C:\\work', env={}, paths=None)
    except base.SpawnFailed:
        return 'spawn_failed'
    except Exception as err:
        return type(err).__name__
    return 'launched'


# ── mxc_context.py: a limit that is finite but overflows its millisecond form ──

@pytest.mark.xfail(strict=True, reason='archeus/node/mxc_context.py:111-113 a finite timeout_s '
                   'whose millisecond value overflows escapes launch(): int(inf) raises '
                   'OverflowError, which the ValueError handler does not map to SpawnFailed')
def test_a_finite_timeout_whose_milliseconds_overflow_is_a_spawn_failure():
    authority = _Authority()
    outcome = _launch_outcome(_context({'timeout_s': 1e308}, authority))
    assert outcome == 'spawn_failed'
    assert authority.established == 0


# ── mxc_context.py: a boolean is not a timeout ──

def test_a_boolean_timeout_is_refused_before_any_launch_is_established():
    authority = _Authority()
    assert _launch_outcome(_context({'timeout_s': True}, authority)) == 'spawn_failed'
    assert authority.established == 0


# ── mxc_context.py: an explicit output bound replaces the stream default ──

def test_an_output_bound_replaces_the_stream_default_and_invents_no_total():
    assert _context({'output_bytes': 40})._limits() == {'transport': {'output_limit': 40}}


@pytest.mark.xfail(strict=True, reason='archeus/node/mxc_context.py:97-99 total_limit is left to '
                   'mxc_native.py:51, which doubles the stream bound to 2 x STREAM_BYTES; the '
                   'STREAM_BYTES comment at mxc_context.py:19-20 says it bounds what one '
                   'execution can write')
def test_the_default_limits_bound_the_whole_stream_to_stream_bytes():
    transport = _context({})._limits()['transport']
    effective = mxc_native.Transport(None, None, **transport)
    assert effective.total_limit <= STREAM_BYTES


# ── mxc_schema.py: pattern classes are ASCII in JSON Schema ──

def test_a_pattern_matches_ascii_digits_and_word_characters():
    assert validator({'type': 'string', 'pattern': '^\\d+$'})('0123') is True
    assert validator({'type': 'string', 'pattern': '^\\w+$'})('ab_9') is True


@pytest.mark.xfail(strict=True, reason='archeus/node/mxc_schema.py:134 re.search on str matches '
                   'non-ASCII digits and letters for \\d and \\w; ECMA-262, which JSON Schema '
                   'patterns use, matches only [0-9] and [A-Za-z0-9_]')
@pytest.mark.parametrize('key, pattern, value', [
    ('d', '^\\d+$', '\u0663'),
    ('w', '^\\w+$', '\u00e9'),
])
def test_pattern_classes_are_ascii_as_json_schema_defines_them(key, pattern, value):
    assert validator({'type': 'string', 'pattern': pattern})(value) is False


# ── mxc_schema.py: a $ref applies beside its sibling keywords ──

def test_a_ref_applies_beside_its_sibling_keywords():
    check = validator({'definitions': {'s': {'type': 'string'}},
                       '$ref': '#/definitions/s', 'minLength': 3})
    assert check('abc') is True
    assert check('ab') is False
    assert check(5) is False


# ── mxc_schema.py: oneOf needs exactly one branch ──

def test_one_of_refuses_a_value_that_two_branches_accept():
    check = validator({'oneOf': [{'type': 'string'}, {'maxLength': 5}]})
    assert check('ab') is False        # both branches accept
    assert check('abcdefg') is True    # only the string branch accepts
    assert check(5) is True            # only the length branch accepts (not a string)


# ── mxc_schema.py: an empty enum is a schema that accepts nothing ──

def test_an_empty_enum_refuses_every_value():
    check = validator({'enum': []})
    assert check('x') is False
    assert check(None) is False


# ── mxc_resources.py: one Windows path spelled two ways is one grant ──

@pytest.mark.xfail(strict=True, reason='archeus/node/mxc_resources.py:78-79 the duplicate-grant '
                   'check compares resource strings case-sensitively, so C:\\Work rw and '
                   'c:\\work ro both pass; mxc_boundary.py:57 treats the two spellings as one '
                   'path and local.py:477 builds planned grants from raw policy paths')
def test_case_variants_of_one_windows_path_are_a_duplicate_grant():
    planned = {'backend': 'mxc', 'tier': 'standard',
               'grants': [{'resource': 'C:\\Work', 'access': 'rw'},
                          {'resource': 'c:\\work', 'access': 'ro'}]}
    try:
        build_record(execution_id='exec-1', pid=41, create_time=900, planned=planned,
                     applied=[], observed=None)
        outcome = 'accepted'
    except ResourceRecordError:
        outcome = 'refused'
    assert outcome == 'refused'
