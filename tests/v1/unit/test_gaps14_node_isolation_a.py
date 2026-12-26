"""T-1487: gap probes for archeus/node/isolation.py 1603-1684: _confined_launch, _quiescent,
_end_child and _tree_bytes.

Ranked, fail-closed first: the unknown-size and unknown-quiescence refusals, then the launch
failure paths that must leave nothing half-started, then the walk boundaries. Every OS seam
is a fake: no Job object, no process, no handle is real. Trees are built under tmp_path; the
symlink probe skips where the host cannot create symlinks.

Covered already, so not repeated: an unclassifiable entry (test_pins_node_isolation_1300_1850
TestTreeBytesUnclassifiable), a launch error that carries a child, and a launch error without
one (same file, TestConfinedLaunchFailedChild).
"""

import os
from types import SimpleNamespace

import pytest

from archeus.node import isolation as iso


def _launcher(tmp_path, held=None):
    obj = object.__new__(iso.Isolation)
    obj._live = {}
    obj.held_job = held or (lambda eid: 'job-1')
    rec = SimpleNamespace(profile='p', execution_id='eid-1')
    req = SimpleNamespace(workspace=str(tmp_path))
    return obj, rec, req


def _raise(err):
    def f(*a, **kw):
        raise err
    return f


def _write(path, n):
    path.write_bytes(b'x' * n)
    return str(path)


def test_a_root_that_is_a_regular_file_is_refused_not_counted(tmp_path):
    with pytest.raises(OSError, match='not a plain directory'):
        iso._tree_bytes([_write(tmp_path / 'root-file', 10)])


def test_a_symlink_inside_the_tree_counts_as_itself_and_its_target_is_never_entered(tmp_path):
    root = tmp_path / 'scratch'
    root.mkdir()
    _write(root / 'a', 100)
    target = tmp_path / 'elsewhere'
    target.mkdir()
    _write(target / 'big', 5000)
    try:
        os.symlink(str(target), str(root / 'link'), target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('this host cannot create symlinks')
    assert iso._tree_bytes([str(root)]) == 100 + os.lstat(root / 'link').st_size


def test_nested_regular_files_are_summed_and_an_empty_root_counts_zero(tmp_path):
    root = tmp_path / 'scratch'
    (root / 'sub' / 'deep').mkdir(parents=True)
    _write(root / 'a', 100)
    _write(root / 'sub' / 'b', 200)
    _write(root / 'sub' / 'deep' / 'c', 300)
    assert iso._tree_bytes([str(root)]) == 600
    empty = tmp_path / 'empty'
    empty.mkdir()
    assert iso._tree_bytes([str(empty)]) == 0


def test_a_walk_of_exactly_the_cap_is_counted_and_one_more_entry_is_refused(tmp_path,
                                                                            monkeypatch):
    monkeypatch.setattr(iso, 'CONFINED_WALK_MAX', 3)
    root = tmp_path / 'scratch'
    root.mkdir()
    for name in ('a', 'b', 'c'):
        _write(root / name, 1)
    assert iso._tree_bytes([str(root)]) == 3
    _write(root / 'd', 1)
    with pytest.raises(OSError, match='more than 3 entries'):
        iso._tree_bytes([str(root)])


def test_a_held_job_that_raises_is_a_launch_failure_with_no_launch_and_nothing_live(tmp_path):
    api = SimpleNamespace(launch=lambda *a, **k: pytest.fail('launched'))
    obj, rec, req = _launcher(tmp_path, held=_raise(RuntimeError('no Job held')))
    result, child = obj._confined_launch(api, rec, req, ['x'], {}, 'in', 'out', 5)
    assert result == 'launch_failed: no Job held' and child is None
    assert obj._live == {}


def test_a_launch_confined_api_owns_stdio_so_open_inherited_is_never_called(tmp_path):
    seen = {}

    class Api:
        def open_inherited(self, path, mode):
            pytest.fail('stdio opened by the caller')

        def launch_confined(self, argv, **kw):
            seen.update(kw)
            return 'child-1'

    obj, rec, req = _launcher(tmp_path)
    result, child = obj._confined_launch(Api(), rec, req, ['x'], {}, 'in', 'out', 5)
    assert (result, child) == (None, 'child-1')
    assert obj._live == {'eid-1': 'child-1'}
    assert seen['stdin_path'] == 'in' and seen['out_path'] == 'out'


def test_stdio_opens_stdin_read_and_out_append_and_closes_both_past_a_failing_close(tmp_path):
    opened, closed = [], []

    class Api:
        def open_inherited(self, path, mode):
            opened.append((path, mode))
            return 'h-' + mode

        def close_handle(self, h):
            closed.append(h)
            if h == 'h-read':
                raise OSError('close failed')

        def launch(self, argv, **kw):
            assert (kw['stdin'], kw['stdout']) == ('h-read', 'h-append')
            return 'child-2'

    obj, rec, req = _launcher(tmp_path)
    result, child = obj._confined_launch(Api(), rec, req, ['x'], {}, 'in', 'out', 5)
    assert (result, child) == (None, 'child-2')
    assert opened == [('in', 'read'), ('out', 'append')]
    assert closed == ['h-read', 'h-append']


def test_a_second_open_that_fails_closes_the_first_handle_and_never_launches(tmp_path):
    closed = []
    calls = []

    class Api:
        def open_inherited(self, path, mode):
            calls.append(mode)
            if mode == 'append':
                raise OSError('disk full')
            return 'h-read'

        def close_handle(self, h):
            closed.append(h)

        def launch(self, *a, **kw):
            pytest.fail('launched with a half-open stdio')

    obj, rec, req = _launcher(tmp_path)
    result, child = obj._confined_launch(Api(), rec, req, ['x'], {}, 'in', 'out', 5)
    assert result.startswith('launch_failed: disk full') and child is None
    assert closed == ['h-read'] and calls == ['read', 'append'] and obj._live == {}


@pytest.mark.parametrize('count, why', [
    (0.0, '0.0 still in the Job'), (True, 'True still in the Job'), (None, 'None still in the Job'),
])
def test_a_job_count_that_is_not_an_int_zero_is_never_quiescent(monkeypatch, count, why):
    monkeypatch.setattr(iso, 'EXIT_WAIT_S', 0)
    api = SimpleNamespace(job_active_processes=lambda job: count)
    assert iso.Isolation._quiescent(api, 'job-1') == 'quiescence_unknown: ' + why


def test_quiescence_is_unknown_without_a_job_or_a_count_and_when_the_count_raises(monkeypatch):
    monkeypatch.setattr(iso, 'EXIT_WAIT_S', 0)
    assert iso.Isolation._quiescent(SimpleNamespace(), 'job-1') == \
        'quiescence_unknown: no Job count to read'
    counted = SimpleNamespace(job_active_processes=lambda job: pytest.fail('read a count'))
    assert iso.Isolation._quiescent(counted, None) == 'quiescence_unknown: no Job count to read'
    gone = SimpleNamespace(job_active_processes=_raise(OSError('gone')))
    assert iso.Isolation._quiescent(gone, 'job-1') == 'quiescence_unknown: gone'
    zero = SimpleNamespace(job_active_processes=lambda job: 0)
    assert iso.Isolation._quiescent(zero, 'job-1') is None


def test_end_child_is_a_no_op_without_cancel_and_passes_its_reason_to_cancel():
    iso._end_child(object(), 'stop')
    got = []

    class Child:
        def cancel(self, reason):
            got.append(reason)

    iso._end_child(Child(), 'stop')
    assert got == ['stop']
