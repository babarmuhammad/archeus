from types import SimpleNamespace

import pytest

from archeus.node import origin_windows


class _BrokenReaders:
    def attest_kwargs(self, port):
        raise RuntimeError('reader failed')


def test_an_attest_that_raises_leaves_no_pending_entry_behind():
    backend = origin_windows.WindowsOriginBackend(readers=_BrokenReaders())
    context = SimpleNamespace(accept_generation='gen-1', remote_endpoint=('127.0.0.1', 5000))
    with pytest.raises(RuntimeError):
        backend.attest(context)
    assert 'gen-1' not in backend._rebound
