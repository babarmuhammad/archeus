"""fyq831 OWNER pins: behaviour the fix would change, pinned as strict xfail. Existing pins are not edited."""

import hashlib
import os

import pytest

from archeus.infra.paths import stop_sentinel
from archeus.node import staging
from archeus.node.local import LocalNode


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: clear_estop restores a moved-aside stop in a finally; when that restore fails the '
    'newer stop is no longer at its path. Recommended: retry the restore and refuse the rearm '
    'when it still fails'))
def test_a_failed_restore_leaves_the_newer_stop_at_its_path(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    path = stop_sentinel()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('held-token')
    real_replace = os.replace

    def refuse_restore(src, dst, *a, **k):
        if str(dst) == path:
            raise PermissionError(13, 'locked', str(src))
        return real_replace(src, dst, *a, **k)

    monkeypatch.setattr(os, 'replace', refuse_restore)
    try:
        LocalNode.clear_estop('expected-token')
    except OSError:
        pass
    with open(path, encoding='utf-8') as f:
        assert f.read() == 'held-token'


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: _stage_pinned leaves a partial destination when a copy fails. The staging module '
    'pins that nothing is deleted (tests/v1/unit/test_pv20_mxc_staging_gaps.py, '
    'tests/v1/unit/test_pv20_runtime_stage.py), so cleanup needs a policy: a caller-side remove '
    'or a marker file'))
def test_a_failed_copy_leaves_no_partial_destination(tmp_path):
    src = tmp_path / 'src'
    src.mkdir()
    (src / 'a.bin').write_bytes(b'aaa')
    (src / 'b.bin').write_bytes(b'bbb')
    dest = tmp_path / 'dest'
    pins = {'a.bin': hashlib.sha256(b'aaa').hexdigest(), 'b.bin': 'f' * 64}
    with pytest.raises(staging.StageError):
        staging._stage_pinned(str(src), str(dest), pins, lambda root, pins=None: None)
    assert not dest.exists()
