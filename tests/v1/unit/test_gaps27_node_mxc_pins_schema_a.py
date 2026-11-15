"""T-1955 (P20 probe): the reviewed pins, the pinned-schema checker, the MXC launch limits and
the PV-20 switch values, probed for fail-open paths and edge inputs.

Pure functions only. Pins tests point `mxc_pins` at a file under tmp_path; the launch probe
uses a fake authority and boundary, so no process, container, socket or native call runs.
Existing coverage (test_gaps12_node_mxc_pins_a, test_pv20_mxc_pins, test_gaps2/8 schema,
test_gaps15/gaps2 context, test_pv20_activate) is not repeated here.

Strict xfails name the source line whose behaviour disagrees with the premise.
"""

import hashlib
import json
from dataclasses import fields
from types import SimpleNamespace

import pytest

from archeus.harnesses import base
from archeus.node import mxc_context, mxc_pins, mxc_schema, pv20_switches
from archeus.node.mxc_schema import SchemaError, validator
from archeus.node.pv20_switches import Pv20Switches

H = 'a' * 64
DOC = {
    'pins_version': 1,
    'mxc_sdk': {'version': '1.0.1', 'files': {'package.json': H, 'bin/x64/wxc-exec.exe': H}},
    'policy_schema': {'path': 'schema/policy.json'},
    'claude_code': {'version': '2.1.0', 'files': {'claude.exe': H}},
}
SWITCH_NAMES = [f.name for f in fields(Pv20Switches)]


@pytest.fixture
def pins(tmp_path, monkeypatch):
    path = tmp_path / 'mxc_pins.json'
    monkeypatch.setattr(mxc_pins, 'PINS_FILE', str(path))
    monkeypatch.setattr(mxc_pins, 'PINS_DIGEST', mxc_pins.digest(DOC))
    path.write_text(json.dumps(DOC), encoding='utf-8')

    def put(value, *, bump=True):
        path.write_text(json.dumps(value), encoding='utf-8')
        if bump:
            monkeypatch.setattr(mxc_pins, 'PINS_DIGEST', mxc_pins.digest(value))
    return SimpleNamespace(put=put, path=path, monkeypatch=monkeypatch)


def edited(**changes):
    doc = json.loads(json.dumps(DOC))
    doc.update(changes)
    return doc


# ── pins: a missing, empty, corrupt or non-object pins file refuses ──

def test_pinned_fixture_is_valid_so_refusals_below_are_the_probe_not_the_fixture(pins):
    assert mxc_pins.artifact('mxc_sdk', version='1.0.1',
                             required=('package.json', 'bin/x64/wxc-exec.exe'))['package.json'] == H
    assert mxc_pins.artifact('claude_code', required=('claude.exe',)) == {'claude.exe': H}


def test_missing_pins_file_refuses(pins, tmp_path):
    pins.monkeypatch.setattr(mxc_pins, 'PINS_FILE', str(tmp_path / 'gone' / 'mxc_pins.json'))
    with pytest.raises(mxc_pins.PinError, match='cannot be read'):
        mxc_pins.load()


@pytest.mark.parametrize('raw', [b'', b'{"pins_version": 1,', b'\xff\xfe{}', b'\xef\xbb\xbf{}'])
def test_empty_truncated_or_undecodable_pins_file_refuses(pins, raw):
    pins.path.write_bytes(raw)
    with pytest.raises(mxc_pins.PinError):
        mxc_pins.load()


@pytest.mark.parametrize('value', [[1, 2], 'text', 7, None, True])
def test_pins_file_that_is_not_an_object_refuses_once_the_digest_passes(pins, value):
    pins.put(value)
    with pytest.raises(mxc_pins.PinError, match='unknown shape'):
        mxc_pins.load()


def test_a_pins_file_that_is_not_the_reviewed_one_refuses_even_when_well_formed(pins):
    pins.put(edited(mxc_sdk={'version': '1.0.1',
                             'files': {'package.json': 'b' * 64,
                                       'bin/x64/wxc-exec.exe': H}}), bump=False)
    with pytest.raises(mxc_pins.PinError, match='not the reviewed one'):
        mxc_pins.load()


# ── pins: digests are compared exactly ──

@pytest.mark.parametrize('digest_of', [
    lambda d: d.upper(),
    lambda d: d + '\n',
    lambda d: ' ' + d,
    lambda d: d[:63],
    lambda d: d + '0',
], ids=['uppercase', 'trailing-newline', 'leading-space', 'truncated', 'extra-long'])
def test_the_pins_digest_is_compared_exactly(pins, digest_of):
    pins.monkeypatch.setattr(mxc_pins, 'PINS_DIGEST', digest_of(mxc_pins.digest(DOC)))
    with pytest.raises(mxc_pins.PinError):
        mxc_pins.load()


# ── pins: each recorded hash is a full lowercase SHA-256 and nothing else ──

@pytest.mark.parametrize('value', [
    'A' * 64, H.upper(), H + '\n', ' ' + H, H + ' ', H[:63], H + '0', 'g' * 64,
    '', 'UNSET', 5, None, [H], True,
], ids=['upper', 'upper-mixed', 'newline', 'lead-space', 'trail-space', 'truncated',
        'extra-long', 'non-hex', 'empty', 'unset', 'int', 'none', 'list', 'bool'])
def test_a_recorded_hash_must_be_a_full_lowercase_hex_digest(value):
    with pytest.raises(mxc_pins.PinError):
        mxc_pins.check_files({'a.bin': value}, ('a.bin',))


def test_a_pin_for_another_binary_does_not_satisfy_a_required_name(pins):
    pins.put(edited(claude_code={'version': '2.1.0', 'files': {'other.exe': H}}))
    with pytest.raises(mxc_pins.PinError):
        mxc_pins.artifact('claude_code', required=('claude.exe',))


def test_a_required_name_missing_from_the_sdk_pins_refuses(pins):
    pins.put(edited(mxc_sdk={'version': '1.0.1', 'files': {'package.json': H}}))
    with pytest.raises(mxc_pins.PinError):
        mxc_pins.artifact('mxc_sdk', version='1.0.1',
                          required=('package.json', 'bin/x64/wxc-exec.exe'))


@pytest.mark.parametrize('path', [5, None, '', '../escape.json', '/abs.json', 'C:x.json'])
def test_a_policy_schema_path_that_is_not_a_safe_string_refuses(pins, path):
    pins.put(edited(policy_schema={'path': path}))
    with pytest.raises(mxc_pins.PinError):
        mxc_pins.schema_path()


# ── schema: wrong types, booleans, non-finite and huge numbers ──

@pytest.mark.parametrize('schema_type, value', [
    ('string', 5), ('object', []), ('array', {}), ('boolean', 0), ('null', 0),
    ('integer', '1'), ('number', '1.5'), ('integer', None), ('string', None),
])
def test_a_value_of_the_wrong_json_type_is_refused(schema_type, value):
    assert validator({'type': schema_type})(value) is False


def test_bool_is_never_an_integer_or_a_member_of_an_int_enum():
    assert validator({'type': 'integer', 'minimum': 0, 'maximum': 1})(True) is False
    assert validator({'enum': [1]})(True) is False
    assert validator({'const': 0})(False) is False


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), float('-inf')])
def test_non_finite_numbers_are_refused_at_any_depth(bad):
    assert validator({'type': 'number'})(bad) is False
    assert validator({'type': 'object'})({'k': bad}) is False
    assert validator({'type': 'array'})([1, bad]) is False
    assert validator({'const': 1.0})(bad) is False


def test_huge_integers_compare_exactly_without_an_overflow():
    big = 10 ** 400
    assert validator({'type': 'integer', 'maximum': 10 ** 401})(big) is True
    assert validator({'type': 'integer', 'minimum': 10 ** 401})(big) is False
    assert validator({'type': 'number'})(big) is True
    assert validator({'enum': [big]})(big) is True
    assert validator({'enum': [big]})(big + 1) is False


# ── schema: unhashable values and uniqueness ──

def test_unhashable_enum_and_const_members_compare_by_value():
    assert validator({'enum': [[1, 2], {'a': 1}]})([1, 2]) is True
    assert validator({'enum': [[1, 2], {'a': 1}]})({'a': 1}) is True
    assert validator({'enum': [[1, 2]]})([2, 1]) is False
    assert validator({'const': {'k': [1, {'z': 2}]}})({'k': [1, {'z': 2.0}]}) is True


def test_unique_items_treats_equal_containers_as_repeats():
    check = validator({'type': 'array', 'uniqueItems': True})
    assert check([[1], [1]]) is False
    assert check([{'a': 1}, {'a': 1.0}]) is False
    assert check([[1], [2], {'a': 1}]) is True


# ── schema: long strings and control characters ──

def test_a_megabyte_string_is_refused_by_length_without_exception():
    assert validator({'type': 'string', 'maxLength': 100})('x' * 1_000_000) is False


@pytest.mark.parametrize('value', ['a\x00b', 'a\nb', 'a\tb', 'a\x1fb'])
def test_a_pattern_can_exclude_control_characters(value):
    check = validator({'type': 'string', 'pattern': '^[^\\x00-\\x1f]*$'})
    assert check(value) is False
    assert check('ab') is True


# ── switches: odd spellings are refused, not coerced ──

@pytest.mark.parametrize('spelling', ['TRUE', ' 1', 'yes', '', 'true', 'True', 1, 0, None])
def test_a_switch_value_that_is_not_a_real_bool_refuses(spelling):
    with pytest.raises(ValueError):
        Pv20Switches(native_run=spelling)


@pytest.mark.parametrize('name', SWITCH_NAMES)
def test_one_switch_open_alone_is_a_mixed_bundle_and_refuses(name):
    with pytest.raises(ValueError):
        Pv20Switches(**{name: True})


def test_an_unknown_switch_name_refuses_at_construction():
    with pytest.raises(TypeError):
        Pv20Switches(native_gate=True)


@pytest.mark.parametrize('name', SWITCH_NAMES)
def test_an_absent_bundle_reads_every_switch_as_closed(name):
    assert pv20_switches.enabled(None, name) is False


@pytest.mark.parametrize('name', SWITCH_NAMES)
def test_a_bundle_reads_each_switch_by_its_own_value(name):
    assert pv20_switches.enabled(Pv20Switches(), name) is False
    assert pv20_switches.enabled(Pv20Switches(**{f: True for f in SWITCH_NAMES}), name) is True


def test_an_unknown_switch_name_on_a_real_bundle_raises_instead_of_reading_closed():
    with pytest.raises(AttributeError):
        pv20_switches.enabled(Pv20Switches(), 'nativ_run')


@pytest.mark.parametrize('unreadable', [
    {'native_run': True}, object(), SimpleNamespace(native_run=True), 1, 'open',
])
def test_a_switch_source_that_is_not_a_bundle_refuses_and_never_reads_open(unreadable):
    with pytest.raises(TypeError):
        pv20_switches.enabled(unreadable, 'native_run', True)


def test_a_bundle_subclass_is_refused_rather_than_trusted():
    class Sub(Pv20Switches):
        pass

    with pytest.raises(TypeError):
        pv20_switches.checked(Sub())
    assert pv20_switches.checked(None) is None


# ── launch limits: a non-finite or wrongly typed timeout refuses the launch ──

class _Boundary:
    def __init__(self):
        self.calls = []

    def launch(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        raise AssertionError('the boundary must not be reached with a refused limit')


def _context(limits):
    boundary = _Boundary()
    authority = SimpleNamespace(
        establish=lambda request, paths: SimpleNamespace(profile='p', execution_id='e'),
        boundary=boundary, held_job=lambda execution_id: None,
        _save=lambda rec: None, _live={}, children={})
    request = SimpleNamespace(execution_id='e', process_seq=1, limits=limits)
    return mxc_context.MxcIsolationContext(authority, request), boundary


@pytest.mark.parametrize('timeout', [float('nan'), float('inf'), float('-inf'), 'soon', None])
def test_a_non_finite_or_mistyped_timeout_never_reaches_the_boundary(timeout):
    ctx, boundary = _context({'timeout_s': timeout})
    with pytest.raises(base.SpawnFailed, match='launch_failed'):
        ctx.launch(['x'], cwd='.', env={}, paths=None)
    assert boundary.calls == []


@pytest.mark.xfail(strict=True, reason=(
    'archeus/node/mxc_context.py:96 int(limits["timeout_s"] * 1000) multiplies a string '
    'timeout: "5" * 1000 is a 1000-digit string that int() accepts, so the boundary gets a '
    'timeout_ms of that size instead of a refusal'))
def test_a_string_timeout_is_refused_not_multiplied_into_a_huge_deadline():
    ctx, boundary = _context({'timeout_s': '5'})
    with pytest.raises(base.SpawnFailed):
        ctx.launch(['x'], cwd='.', env={}, paths=None)
    assert boundary.calls == []


# ── schema: the keyword shape is not audited (see xfails) ──

def test_a_schema_with_a_well_formed_enum_still_applies_it():
    assert validator({'type': 'string', 'enum': ['p', 'q']})('p') is True
    assert validator({'type': 'string', 'enum': ['p', 'q']})('pq') is False


@pytest.mark.xfail(strict=True, reason=(
    'archeus/node/mxc_schema.py:122 re.search with a `$` anchor matches before a trailing '
    'newline, so pattern ^[a-z]+$ admits "abc\\n"; ECMA-262 `$` (the JSON Schema dialect) '
    'does not'))
def test_pattern_anchor_does_not_admit_a_trailing_newline():
    assert validator({'type': 'string', 'pattern': '^[a-z]+$'})('abc\n') is False


@pytest.mark.xfail(strict=True, reason=(
    'archeus/node/mxc_schema.py:34 and 91: _audit passes `enum` through without checking its '
    'shape, and _ok iterates a string enum by character, so enum "ab" admits "a"'))
def test_a_non_list_enum_is_refused_up_front():
    with pytest.raises(SchemaError):
        validator({'enum': 'ab'})


@pytest.mark.xfail(strict=True, reason=(
    'archeus/node/mxc_schema.py:34 and 103: _audit passes `required` through without checking '
    'its shape, and _ok iterates a string by character, so required "abc" only requires a, b, c'))
def test_a_non_list_required_is_refused_up_front():
    with pytest.raises(SchemaError):
        validator({'type': 'object', 'required': 'abc'})


# ── pins: a name with control characters is not a safe relative path ──

@pytest.mark.xfail(strict=True, reason=(
    'archeus/node/mxc_pins.py:36-37 safe_name accepts NUL and control characters in a '
    'relative name, so "a\\x00b" and "bin/x\\n.exe" pass as safe paths'))
def test_a_name_with_control_characters_is_not_a_safe_relative_path():
    assert mxc_pins.safe_name('a\x00b') is False
    assert mxc_pins.safe_name('bin/x\n.exe') is False


# ── switches: an absent bundle with a `True` default reads open ──

@pytest.mark.xfail(strict=True, reason=(
    'archeus/node/pv20_switches.py:29-30 enabled returns the default for any name when the '
    'bundle is None, so a misspelled name reads as the default (True) with no error, while a '
    'real bundle raises AttributeError for the same name'))
def test_an_unknown_switch_name_is_refused_even_without_a_bundle():
    with pytest.raises(AttributeError):
        pv20_switches.enabled(None, 'nativ_run', True)
