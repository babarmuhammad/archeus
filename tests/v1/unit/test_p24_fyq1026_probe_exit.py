"""Triage fyq1026 (Qwen T-2558 F10): nd0 probe main exits non-zero when the verdict is FAIL."""
import pytest

from tools.pv20_appc import nd0_probe as P
from v1.unit.test_nd0_probe import OWNER, FakeBindings, real_cli


def test_a_fail_verdict_exits_non_zero(tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    fb = FakeBindings(root, codes=(0xC0000135, 1))
    rc = P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(tmp_path / 'rec.json')],
                bindings_factory=lambda: fb, owner=lambda: OWNER)
    assert rc != 0
