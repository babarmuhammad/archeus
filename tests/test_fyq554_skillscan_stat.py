"""fyq554: scan_bundle answers a file it cannot stat with a finding, not an exception."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import skillscan


def test_unstatable_file_is_reported_not_raised(monkeypatch, tmp_path):
    (tmp_path / 'bin').mkdir()
    (tmp_path / 'bin' / 'x.md').write_text('hello\n', encoding='utf-8')
    real = os.path.getsize

    def flaky(p):
        if p.endswith('x.md'):
            raise OSError('vanished')
        return real(p)

    monkeypatch.setattr(skillscan.os.path, 'getsize', flaky)
    findings, _stats = skillscan.scan_bundle(str(tmp_path), [('bin/x.md', 'dest/x.md', 'skill')])
    assert any(f[1] == 'bin/x.md' and f[2] == 'could not be stat-ed' for f in findings), findings
