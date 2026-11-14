"""T-1791: probes for branches of `archeus/node/seed.py` that the existing seed tests
(test_seed, test_pins_node_seed, test_gaps2/3_node_seed, test_gaps12_node_seed_a) do
not name. Each test names its source line.

seed.py:141-144  _copy: the read-back of the written copy fails -> 'cannot be read back'
seed.py:178-181  _scan: a scan that raises a non-SeedError -> 'the scan raised', chained
seed.py:178-179  _scan: a SeedError from the scan passes through as the same object
seed.py:153-155  _make: a directory already made in this seed is not made again
seed.py:197      _pairs: a non-string entry in `files` (import_back) is not refused as
                 'not a relative path'; it raises AttributeError from `.split`
seed.py:200-203  _rows: the same non-string entry through seed_copy is refused by _rel
                 (control for the xfail above)

Real files under tmp_path only. The read-back fault is a faked `seed._sha`, the scans are
fakes the test hands in. No `os` patch, no symlink, no subprocess, no network, no real home.
"""

import os

import pytest

from archeus.node import seed

FIRST = b'first\n'


def source_tree(tmp_path, name='src'):
    root = tmp_path / name
    root.mkdir()
    (root / 'one.txt').write_bytes(FIRST)
    return root


def scan_ok():
    calls = []

    def scan(root):
        calls.append(root)
        return []

    return scan, calls


def test_a_copy_that_cannot_be_read_back_is_refused_by_name_and_kept(tmp_path, monkeypatch):
    src = source_tree(tmp_path)
    dest = tmp_path / 'seed'
    real_sha = seed._sha

    def sha(path):
        if str(path).startswith(str(dest)):
            raise OSError(5, 'read refused')
        return real_sha(path)

    monkeypatch.setattr(seed, '_sha', sha)
    scan, calls = scan_ok()
    with pytest.raises(seed.SeedError, match='the copy cannot be read back: one.txt'):
        seed.seed_copy({'one.txt': src / 'one.txt'}, dest, scan)
    assert (dest / 'one.txt').read_bytes() == FIRST
    assert calls == []


def test_a_scan_that_raises_is_refused_as_a_seed_error_and_removes_nothing(tmp_path):
    src = source_tree(tmp_path)
    dest = tmp_path / 'seed'

    def scan(root):
        raise ValueError('scanner broke')

    with pytest.raises(seed.SeedError, match='the scan raised, the tree stands untouched') as err:
        seed.seed_copy({'one.txt': src / 'one.txt'}, dest, scan)
    assert isinstance(err.value.__cause__, ValueError)
    assert (dest / 'one.txt').read_bytes() == FIRST


def test_a_seed_error_from_the_scan_passes_through_as_the_same_object(tmp_path):
    src = source_tree(tmp_path)
    dest = tmp_path / 'seed'
    refusal = seed.SeedError('custom refusal from the scan')

    def scan(root):
        raise refusal

    with pytest.raises(seed.SeedError) as err:
        seed.seed_copy({'one.txt': src / 'one.txt'}, dest, scan)
    assert err.value is refusal
    assert (dest / 'one.txt').read_bytes() == FIRST


def test_a_directory_already_made_in_this_seed_is_not_made_again(tmp_path):
    root = tmp_path / 'seed'
    root.mkdir()
    root_s = str(root)
    made = {os.path.normcase(root_s), os.path.normcase(seed._under(root_s, 'a'))}
    seed._make(root_s, 'a/x.txt', made)
    assert not (root / 'a').exists()


def test_a_directory_not_yet_made_in_this_seed_is_made_once_and_recorded(tmp_path):
    root = tmp_path / 'seed'
    root.mkdir()
    root_s = str(root)
    made = {os.path.normcase(root_s)}
    seed._make(root_s, 'a/x.txt', made)
    assert (root / 'a').is_dir()
    assert os.path.normcase(seed._under(root_s, 'a')) in made


@pytest.mark.parametrize('bad', [5, None, b'one.txt'])
def test_a_non_string_name_is_refused_as_not_a_relative_path_by_seed_copy(tmp_path, bad):
    src = source_tree(tmp_path)
    dest = tmp_path / 'seed'
    scan, calls = scan_ok()
    with pytest.raises(seed.SeedError, match='not a relative path'):
        seed.seed_copy({bad: src / 'one.txt'}, dest, scan)
    assert not dest.exists()
    assert calls == []


@pytest.mark.parametrize('bad', [5, None])
@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: archeus/node/seed.py:197 _pairs calls rel.split before '
                          '_rel (seed.py:203) can refuse a non-string name, so import_back '
                          'raises AttributeError instead of SeedError')
def test_a_non_string_name_is_refused_as_not_a_relative_path_by_import_back(tmp_path, bad):
    root = source_tree(tmp_path, name='node')
    dest = tmp_path / 'imported'
    scan, calls = scan_ok()
    with pytest.raises(seed.SeedError, match='not a relative path'):
        seed.import_back(root, [bad], dest, scan)
    assert not dest.exists()
    assert calls == []
