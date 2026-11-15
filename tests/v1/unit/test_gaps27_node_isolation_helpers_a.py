"""T-1946 (P20 probe, security): pure helpers of `archeus/node/isolation.py` on plain data.

Covers grant-path containment and validation, the hook command's stage check (option-shaped
values refused before any stage is verified), and the persisted-record shape checks for
numeric fields (bool, NaN, huge ints). Nothing here creates a profile, job, process, ACL or
socket: `staging.verify` is faked, and the boundary is a fake that answers from plain data.
Paths live under tmp_path, and relative paths are reached by chdir into tmp_path.

Strict xfails name the source line that accepts what the probe refuses.
"""

import os

import pytest

from archeus.core.domain import ids
from archeus.node import isolation as iso
from archeus.node import staging

EID = ids.new_id('execution')
SID = 'S-1-15-2-7'


class _Api:
    def derive_sid(self, execution_id):
        return SID

    def grant_established(self, path, sid, access):
        return True

    def broad_write_grant(self, path, sid):
        return False

    def granted_to(self, path, sid):
        return False

    def capability_grants(self):
        return ()

    def available(self):
        return True


def _layout(base):
    for name in ('ws', 'req', 'res', 'ctl', 'state', 'stage'):
        os.makedirs(os.path.join(base, name), exist_ok=True)
    with open(os.path.join(base, 'res', 'settings.json'), 'w', encoding='utf-8') as f:
        f.write('{}')


def _request(p):
    grants = (iso.Grant(p('ws'), 'rw', 'workspace'),
              iso.Grant(p('stage'), 'rx', 'runtime'),
              iso.Grant(p('stage'), 'rx', 'hook'),
              iso.Grant(p('req'), 'rw', 'request'),
              iso.Grant(p('res'), 'rx', 'response'),
              iso.Grant(p('ctl'), 'rx', 'sentinel'),
              iso.Grant(p('state'), 'rw', 'state'))
    return iso.IsolationRequest(execution_id=EID, workspace=p('ws'), grants=grants,
                                mailbox=p('req'), response=p('res'), sentinel=p('ctl'),
                                spawn_config=os.path.join(p('res'), 'settings.json'),
                                state_dir=p('state'),
                                core_state=p('core'),
                                broker='broker')


def _grants_hold(request):
    identity = {'created': True, 'sid': SID, 'profile': iso.profile_name(EID),
                'package_dir': ''}
    return iso.check_invariant(_Api(), request, identity, {})['grants'][0]


def test_a_grant_named_with_a_trailing_separator_or_dotdot_is_the_same_directory(tmp_path):
    root = str(tmp_path / 'root')
    os.makedirs(root)
    inner = os.path.join(root, 'a')
    assert iso._within(root + os.sep, root) is True
    assert iso._within(os.path.join(root, 'a', '..', 'a'), inner) is True
    assert iso._separate([root, root + os.sep]) is False


def test_grants_nested_in_one_another_are_not_separate_but_siblings_are(tmp_path):
    root = str(tmp_path / 'root')
    inner = os.path.join(root, 'a')
    assert iso._separate([root, inner]) is False
    assert iso._separate([inner, os.path.join(root, 'b')]) is True


def test_an_option_shaped_hook_command_is_refused_before_the_stage_is_verified(
        tmp_path, monkeypatch):
    stage = str(tmp_path / 'stage')
    monkeypatch.setattr(staging, 'verify', lambda s: pytest.fail('stage was verified'))
    py = os.path.join(stage, 'python.exe')
    hook = os.path.join(stage, staging.HOOK)
    for cmd in ((py, '-x', hook), ('-x', '-I', hook), (py, '--', hook)):
        with pytest.raises(iso.base.SpawnFailed, match='not a staged one'):
            iso._staged(cmd)


def test_a_hook_command_naming_another_stage_is_refused_before_verification(
        tmp_path, monkeypatch):
    monkeypatch.setattr(staging, 'verify', lambda s: pytest.fail('stage was verified'))
    stage, other = str(tmp_path / 'stage'), str(tmp_path / 'other')
    with pytest.raises(iso.base.SpawnFailed, match='not one stage'):
        iso._staged((os.path.join(stage, 'python.exe'), '-I', os.path.join(other, staging.HOOK)))


def test_grant_paths_that_are_absolute_and_present_hold_the_grants_condition(tmp_path):
    _layout(str(tmp_path))
    assert _grants_hold(_request(lambda n: os.path.join(str(tmp_path), n))) is True


def test_a_huge_integer_in_a_numeric_field_is_accepted_without_overflow():
    assert iso._shape_problem({'at': 10 ** 400}, iso._RECORD_TYPES) == ''


def test_a_nan_pid_is_malformed():
    assert iso._shape_problem({'pid': float('nan')}, iso._RECORD_TYPES) == 'malformed:pid'


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/isolation.py:336-345 check_invariant's grants condition accepts "
    "relative workspace and grant paths: they resolve against the process cwd "
    "(_norm at isolation.py:411-412 uses abspath) instead of being refused"))
def test_relative_grant_paths_do_not_hold_the_grants_condition(tmp_path, monkeypatch):
    _layout(str(tmp_path))
    monkeypatch.chdir(tmp_path)
    assert _grants_hold(_request(lambda n: n)) is False


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/isolation.py:575 _RECORD_TYPES 'attempts': int accepts a bool, "
    "since bool is an int subclass"))
def test_a_boolean_attempts_is_not_a_valid_record_field():
    assert iso._shape_problem({'attempts': True}, iso._RECORD_TYPES) != ''


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/isolation.py:576 _RECORD_TYPES 'gen': int accepts a bool, and True "
    "compares equal to generation 1"))
def test_a_boolean_generation_is_not_a_valid_record_field():
    assert iso._shape_problem({'gen': True}, iso._RECORD_TYPES) != ''


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/isolation.py:574 _RECORD_TYPES 'pid': (int, NoneType) accepts a bool, "
    "so pid true reads as pid 1"))
def test_a_boolean_pid_is_not_a_valid_record_field():
    assert iso._shape_problem({'pid': True}, iso._RECORD_TYPES) != ''


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/isolation.py:576 _RECORD_TYPES 'at': (int, float) accepts NaN, which "
    "json.load reads by default and every comparison with it is False"))
def test_a_nan_timestamp_is_not_a_valid_record_field():
    assert iso._shape_problem({'at': float('nan')}, iso._RECORD_TYPES) != ''


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/isolation.py:499 is_test_harness_id matches 'fake'/'test' case-"
    "sensitively, so 'FakeRunner' is not treated as a test harness and a4_eligibility "
    "does not refuse it as production_dispatch"))
def test_a_test_harness_id_is_recognised_in_any_case():
    assert iso.is_test_harness_id('FakeRunner') is True


@pytest.mark.xfail(strict=True, condition=os.sep == '/', reason=(
    "archeus/node/isolation.py:415-418 _within treats an empty root as the filesystem "
    "root on POSIX (b.rstrip(os.sep) + os.sep is '/'), while _norm at 411-412 reads an "
    "empty path as no path at all"))
def test_an_empty_root_contains_no_path():
    assert iso._within(os.path.join(os.sep, 'x'), '') is False
