import shutil
import subprocess
import types

import pytest

from claude_sessions import hooks


@pytest.mark.skipif(shutil.which('sh') is None, reason='needs a POSIX sh')
@pytest.mark.parametrize('times', [1, 2])
def test_posix_beep_writes_bel_bytes_to_stdout(monkeypatch, times):
    monkeypatch.setattr(hooks, 'os', types.SimpleNamespace(name='posix'))
    monkeypatch.setattr(hooks, 'sys', types.SimpleNamespace(platform='linux'))
    out = subprocess.run(['sh', '-c', hooks._beep(times)], capture_output=True).stdout
    assert out == b'\a' * times
