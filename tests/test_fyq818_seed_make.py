import os

import pytest

from archeus.node import seed


@pytest.mark.xfail(strict=True, reason="OWNER: pinned by test_gaps2_node_seed; a denied mkdir reaches the caller as a raw PermissionError")
def test_a_denied_directory_create_is_a_seederror_naming_the_entry(monkeypatch, tmp_path):
    def denied(path):
        raise PermissionError(13, 'denied', path)
    monkeypatch.setattr(seed.os, 'mkdir', denied)
    with pytest.raises(seed.SeedError) as info:
        seed._make(str(tmp_path), 'sub/file.txt', set())
    assert 'sub' in str(info.value)
    assert isinstance(info.value.__cause__, PermissionError)


def test_a_close_failure_on_the_copy_is_a_seederror_naming_the_entry(monkeypatch, tmp_path):
    import builtins

    src = tmp_path / 'src.bin'
    src.write_bytes(b'abc')

    class _CloseFails:
        def __init__(self, f):
            self._f = f

        def __getattr__(self, name):
            return getattr(self._f, name)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._f.close()
            raise OSError(5, 'deferred write failure on close')

    real_open = builtins.open
    monkeypatch.setattr(seed, 'open', lambda p, m: _CloseFails(real_open(p, m)), raising=False)
    with pytest.raises(seed.SeedError) as info:
        seed._copy(str(src), str(tmp_path / 'dst.bin'), 'src.bin')
    assert 'src.bin' in str(info.value)
