"""fyq812 OWNER pins (Qwen T-2524 F1, F2/F3). Each strict xfail states the behaviour a
fix must reach; the fix needs an owner ruling because a pinned test or a design
choice points the other way (see .collab/runs/triage-fyq812.md).

Strict: when an owner ruling lands and the fix passes, the xfail flips to a failure
and the marker is removed in the same change."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_failover as F  # noqa: E402
from tools.pv20_mxc import fixtures  # noqa: E402


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='OWNER: test_failover.py:203 pins a 401 cooling the account; '
                          'a passthrough GET 401 then 502s the next message')
def test_a_passthrough_401_does_not_block_the_next_message(monkeypatch):
    monkeypatch.setattr(F.failover, '_cooling', {}, raising=False)
    F._Clock(monkeypatch)
    up = F._Upstream({None: (401, b'{"error":{"message":"refused"}}', {}),
                      'a': (200, b'{"ok":"a"}', {})})
    F._wire(monkeypatch, up, ['a'])
    px = F._Proxy()
    try:
        assert px.get('/v1/models')[0] == 401
        assert px.post('/v1/messages', {'model': 'a'})[0] == 200
    finally:
        px.close()
        up.close()


@pytest.mark.xfail(strict=True, raises=OSError,
                   reason='OWNER: write_json unlinks its temp after the commit with os.link; '
                          'a failing unlink raises after the file is complete, and create_root '
                          'then rmtrees the fixture')
def test_write_json_returns_when_the_temp_cannot_be_unlinked(tmp_path, monkeypatch):
    real_unlink = Path.unlink

    def stubborn(self, missing_ok=False):
        if self.name.endswith('.pv20-tmp'):
            raise PermissionError('held by an indexer')
        return real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, 'unlink', stubborn)
    fixtures.write_json(tmp_path / 'summary.json', {'a': 1})
    assert json.loads((tmp_path / 'summary.json').read_text(encoding='utf-8')) == {'a': 1}
