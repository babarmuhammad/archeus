"""fyq564: scan_bundle reports 'partly inspected' only for a text file it actually read in part."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import skillscan

PARTLY = 'too large, partly inspected'


def test_oversized_quiet_binary_is_not_called_partly_inspected(tmp_path):
    (tmp_path / 'bin').mkdir()
    (tmp_path / 'bin' / 'logo.png').write_bytes(b'\x89PNG\x00' + b'a' * (skillscan._MAX_BYTES + 10))
    findings, _stats = skillscan.scan_bundle(str(tmp_path), [('bin/logo.png', 'dest/logo.png', 'skill')])
    assert not any(f[2] == PARTLY for f in findings), findings


def test_oversized_unreadable_file_is_not_called_partly_inspected(tmp_path, monkeypatch):
    (tmp_path / 'big.md').write_bytes(b'a' * (skillscan._MAX_BYTES + 10))
    monkeypatch.setattr(skillscan, '_read', lambda p: None)
    findings, _stats = skillscan.scan_bundle(str(tmp_path), [('big.md', 'dest/big.md', 'skill')])
    assert not any(f[2] == PARTLY for f in findings), findings
    assert any(f[2] == 'unreadable' for f in findings), findings
