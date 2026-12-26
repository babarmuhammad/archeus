"""archeus/node/seed.py (path refusal, alias source, import of multiply named sources),
archeus/node/attest.py (clock and reader faults, the user path), archeus/node/pv20_switches.py
(all-or-nothing switch set), and archeus/node/isolation.py (ACE parsing, access rows, the A4
gate, registry SIDs). linkscan.py is covered by test_linkscan*.py and is not repeated here.
Every Windows-only read is faked: lstat answers, the ACE bytes, the process table and the clock
are plain values. Hard links are made with os.link, which works on Windows NTFS and POSIX.
A strict xfail marks a real defect; nothing is fixed here."""

import os
import stat
import types

import pytest

from archeus.node import attest, isolation, pv20_switches, seed


def _ace(type_, mask, sub=(32,), authority=5, flags=0, extra=b''):
    sid = bytes([1, len(sub)]) + authority.to_bytes(6, 'big') + b''.join(
        s.to_bytes(4, 'little') for s in sub)
    body = mask.to_bytes(4, 'little') + sid + extra
    return bytes([type_, flags]) + (4 + len(body)).to_bytes(2, 'little') + body


# ── pv20_switches ──


def _all(value):
    return {f: value for f in pv20_switches.Pv20Switches.__dataclass_fields__}


def test_every_switch_closed_or_every_switch_open_is_accepted():
    pv20_switches.Pv20Switches(**_all(False))
    pv20_switches.Pv20Switches(**_all(True))


def test_one_open_switch_among_closed_ones_is_refused():
    one = dict(_all(False), native_run=True)
    with pytest.raises(ValueError):
        pv20_switches.Pv20Switches(**one)


def test_a_switch_that_is_an_int_and_not_a_bool_is_refused_even_when_the_rest_agree():
    with pytest.raises(ValueError):
        pv20_switches.Pv20Switches(**dict(_all(False), host=0))


def test_a_subclass_of_the_switch_set_is_not_a_switch_set_for_enabled():
    class Sub(pv20_switches.Pv20Switches):
        pass
    with pytest.raises(TypeError):
        pv20_switches.checked(Sub())


def test_enabled_of_a_name_that_is_no_switch_is_refused():
    with pytest.raises(AttributeError):
        pv20_switches.enabled(None, 'no_such_switch')


# ── seed: destination paths and the source side ──


@pytest.mark.parametrize('rel', [
    'CON', 'con.txt', 'a.', 'a ', 'C:x', '\\\\srv\\x', '/abs', 'a/../b', '.git/x',
    'a//b', 'x\x00y', '', './x', 'a/.', 'GIT~1/x',
], ids=['device', 'device-ext', 'trailing-dot', 'trailing-space', 'drive', 'unc', 'absolute',
        'dotdot', 'git', 'empty-part', 'nul', 'empty', 'dot-prefix', 'dot-end', 'git-short'])
def test_a_path_that_is_not_a_plain_relative_name_is_never_seeded(rel):
    with pytest.raises(seed.SeedError):
        seed._rel(rel)


def test_a_plain_nested_relative_path_is_accepted():
    assert seed._rel('dir/sub/file.txt') == 'dir/sub/file.txt'


def test_a_mapping_that_is_bytes_or_empty_seeds_nothing(tmp_path):
    scan = lambda root: []
    with pytest.raises(seed.SeedError):
        seed.seed_copy(b'x', str(tmp_path / 'dest'), scan)
    with pytest.raises(seed.SeedError):
        seed.seed_copy({}, str(tmp_path / 'dest'), scan)
    assert not (tmp_path / 'dest').exists()


def test_two_sources_for_one_destination_differing_only_in_case_are_refused(tmp_path):
    src = tmp_path / 'src.txt'
    src.write_bytes(b'x')
    with pytest.raises(seed.SeedError):
        seed.seed_copy({'A.txt': str(src), 'a.txt': str(src)},
                       str(tmp_path / 'dest'), lambda root: [])


def test_a_refused_scan_leaves_the_copied_tree_standing_and_says_so(tmp_path):
    src = tmp_path / 'src.txt'
    src.write_bytes(b'data')
    dest = tmp_path / 'dest'
    with pytest.raises(seed.SeedError, match='the scan refused: kept.txt'):
        seed.seed_copy({'kept.txt': str(src)}, str(dest), lambda root: ['kept.txt'])
    assert (dest / 'kept.txt').read_bytes() == b'data'


def test_a_source_that_is_an_alias_is_refused_and_never_followed(tmp_path, monkeypatch):
    src = tmp_path / 'link.txt'
    src.write_bytes(b'data')
    real = os.lstat

    def fake_lstat(path, *a, **k):
        st = real(path, *a, **k)
        if os.fspath(path) == str(src):
            return os.stat_result((stat.S_IFLNK | 0o777,) + tuple(st)[1:])
        return st
    monkeypatch.setattr(seed.os, 'lstat', fake_lstat)
    with pytest.raises(seed.SeedError, match='an alias, never followed'):
        seed.seed_copy({'out.txt': str(src)}, str(tmp_path / 'dest'), lambda root: [])


@pytest.mark.xfail(strict=True, reason="defect: archeus/node/seed.py:186-217 _rows/_source lstat "
                   "the source only; a source file with a second name (hard link) is copied "
                   "by import_back and the scan sees only the fresh single-named copy")
def test_an_import_of_a_source_with_a_second_name_is_refused(tmp_path):
    """A hard link inside the execution folder is a second name for its bytes. The copy
    is fresh and single-named, so the scan of the destination cannot see the link, and
    the source is only lstat'd: the bytes of a file that also lives elsewhere get imported."""
    root = tmp_path / 'exec'
    root.mkdir()
    (root / 'data.txt').write_bytes(b'x')
    os.link(str(root / 'data.txt'), str(root / 'second.txt'))
    with pytest.raises(seed.SeedError):
        seed.import_back(str(root), ['data.txt'], str(tmp_path / 'imported'),
                         lambda r: [])


# ── attest ──


def _info(**over):
    base = dict(alive=True, creation_time=100, ancestors=('wxc-exec', 'shell'),
                in_core_job=True, same_session=True, outside_core=True)
    base.update(over)
    return attest.ProcessInfo(**base)


def _binding(**over):
    base = dict(remote_port=5000, pid=7, creation_time=100, accepted_at=10.0,
                core_job_at_accept=True)
    base.update(over)
    return attest.ProcessBinding(**base)


def test_a_clock_that_runs_backwards_expires_the_binding():
    got = attest.binding_valid(_binding(), read_process=lambda pid: _info(),
                               clock=lambda: 9.0)
    assert not got.ok and got.failures == (attest.EXPIRED,)


def test_a_reader_that_returns_a_plain_tuple_instead_of_its_record_is_malformed():
    got = attest.attest_owner(remote_port=5000,
                              resolve_owner=lambda port: attest.PeerOwner(7),
                              read_process=lambda pid: tuple(_info()),
                              clock=lambda: 1.0)
    assert not got.ok and got.failures == (attest.MALFORMED,)


def test_an_infinite_clock_at_accept_is_a_reader_error_and_no_binding():
    got = attest.attest_owner(remote_port=5000,
                              resolve_owner=lambda port: attest.PeerOwner(7),
                              read_process=lambda pid: _info(),
                              clock=lambda: float('inf'))
    assert not got.ok and got.binding is None
    assert got.failures == (attest.READER_ERROR,)


def test_a_user_process_with_a_launcher_ancestor_is_refused_by_attest_peer():
    got = attest.attest_peer(remote_port=5000,
                             resolve_owner=lambda port: attest.PeerOwner(7),
                             read_process=lambda pid: _info(in_core_job=False,
                                                            ancestors=('wxc-exec',)),
                             clock=lambda: 1.0)
    assert not got.ok and got.binding is None


def test_a_user_in_another_session_is_refused_by_attest_peer():
    got = attest.attest_peer(remote_port=5000,
                             resolve_owner=lambda port: attest.PeerOwner(7),
                             read_process=lambda pid: _info(in_core_job=False,
                                                            ancestors=('explorer',),
                                                            same_session=False),
                             clock=lambda: 1.0)
    assert not got.ok and got.binding is None


# ── isolation: the ACE reader, the access rows, the A4 gate, registry SIDs ──


def test_an_ace_type_the_reader_does_not_know_is_refused():
    with pytest.raises(isolation.IsolationUnavailable) as err:
        isolation.parse_ace(_ace(0x7f, 0x1))
    assert err.value.reason == 'dacl_unsupported_ace'


def test_an_ace_shorter_than_its_header_is_malformed():
    with pytest.raises(isolation.IsolationUnavailable) as err:
        isolation.parse_ace(b'\x00' * 10)
    assert err.value.reason == 'dacl_malformed'


def test_a_plain_allow_ace_with_bytes_after_its_sid_is_malformed():
    with pytest.raises(isolation.IsolationUnavailable) as err:
        isolation.parse_ace(_ace(isolation.ACCESS_ALLOWED_ACE_TYPE, 0x1, extra=b'\x00' * 4))
    assert err.value.reason == 'dacl_malformed'


def test_a_sid_authority_past_32_bits_is_unsupported_not_misread():
    with pytest.raises(isolation.IsolationUnavailable) as err:
        isolation.parse_ace(_ace(isolation.ACCESS_ALLOWED_ACE_TYPE, 0x1, authority=2 ** 33))
    assert err.value.reason == 'dacl_unsupported_sid'


def test_a_well_formed_allow_ace_parses_to_its_type_sid_mask_and_flags():
    got = isolation.parse_ace(_ace(isolation.ACCESS_ALLOWED_ACE_TYPE, 0x1200a9,
                                   sub=(32, 544), flags=0x2))
    assert got == (isolation.ACCESS_ALLOWED_ACE_TYPE, 'S-1-5-32-544', 0x1200a9, 0x2)


def test_a_read_row_refuses_any_write_right_and_a_write_row_needs_both_read_and_write():
    assert isolation.access_covered(isolation.FILE_READ_DATA | isolation.FILE_EXECUTE, 'rx')
    assert not isolation.access_covered(isolation.FILE_READ_DATA | isolation.FILE_APPEND_DATA,
                                        'rx')
    assert not isolation.access_covered(isolation.FILE_READ_DATA | isolation.FILE_EXECUTE
                                        | isolation.FILE_DELETE_CHILD, 'rx')
    assert not isolation.access_covered(isolation.WRITE_DAC | isolation.FILE_READ_DATA
                                        | isolation.FILE_WRITE_DATA, 'rw')
    assert not isolation.access_covered(isolation.FILE_READ_DATA, 'rw')


def test_registry_keeps_a_real_sid_and_writes_nothing_for_a_marker_or_no_sid():
    assert isolation.registry_sid('S-1-5-18') == 'S-1-5-18'
    assert isolation.registry_sid('mxc:marker') == ''
    assert isolation.registry_sid(None) == ''


def test_a4_is_not_enforced_yet_and_a_fake_harness_is_never_production_dispatchable():
    assert isolation.a4_enforced() is False
    ok, unmet = isolation.a4_eligibility(harness_id='fake-harness', isolated_launch=True,
                                         job_held=True, sandbox=True, exception_claimed=False,
                                         evidence={'x': 1})
    assert not ok and unmet == ('production_dispatch',)


def test_production_dispatch_is_off_in_this_build():
    assert isolation.production_dispatch_enabled() is False
