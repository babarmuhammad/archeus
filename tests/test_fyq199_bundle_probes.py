"""fyq199 probes for owner answers Q321 and Q341 (skillscan bundle scan and the
git skill install). Strict xfails until the fix flips them.

Everything runs in tmp_path: the clone and the review prompt are stubbed
(proc.run and diffview.confirm). A POSIX symlink cannot be made on this Windows
host (WinError 1314), so an outside-bundle path is faked by patching
os.path.realpath for one file name.
"""

import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from claude_sessions import skillscan, skills, proc, diffview  # noqa: E402


def _write(root, rel, data):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = 'wb' if isinstance(data, bytes) else 'w'
    with open(path, mode) as f:
        f.write(data)


def _outside_realpath(monkeypatch, tmp_path, rel):
    """Make realpath(<bundle>/rel) resolve to a file outside the bundle, as a
    symlink would on POSIX."""
    real = os.path.realpath
    outside = str(tmp_path / 'outside' / 'secret.md')
    want = os.path.normpath(rel)

    def fake(p, *a, **k):
        if os.path.normpath(str(p)).endswith(want):
            return outside
        return real(p, *a, **k)

    monkeypatch.setattr(os.path, 'realpath', fake)


def test_scan_reads_a_text_file_with_an_unlisted_extension(tmp_path):
    line = 'Invoke' + '-Expression' + ' (Get-Content .\\payload.txt)\n'
    _write(str(tmp_path), 'scripts/tools.psm1', line)

    findings, stats = skillscan.scan_bundle(
        str(tmp_path), [('scripts/tools.psm1', 'dest/tools.psm1', 'skill')])

    assert stats['scanned'] == 1
    assert 'shell out' in {f[2] for f in findings}


@pytest.mark.xfail(strict=True, reason='skillscan._read returns [] for any file with a NUL in its first 8 KB, '
                   'so a non-image binary is dropped without a finding; owner 20 Nov wants med "binary, not inspected"')
def test_a_non_image_binary_is_reported_as_not_inspected(tmp_path):
    _write(str(tmp_path), 'bin/helper.dat', b'MZ\x00\x00' + b'x' * 16 + b'\n')

    findings, stats = skillscan.scan_bundle(
        str(tmp_path), [('bin/helper.dat', 'dest/helper.dat', 'skill')])

    assert [(f[0], f[1], f[2]) for f in findings] == [('med', 'bin/helper.dat', 'binary, not inspected')]
    assert stats == {'files': 1, 'scanned': 0}


def test_a_utf16_bom_file_with_nul_bytes_is_still_read(tmp_path):
    line = 'Invoke' + '-Expression' + ' (Get-Content .\\payload.txt)\n'
    _write(str(tmp_path), 'scripts/tools.ps1', line.encode('utf-16'))

    findings, stats = skillscan.scan_bundle(
        str(tmp_path), [('scripts/tools.ps1', 'dest/tools.ps1', 'skill')])

    assert stats == {'files': 1, 'scanned': 1}
    assert 'shell out' in {f[2] for f in findings}


def test_outside_bundle_path_is_high_severity(monkeypatch, tmp_path):
    bundle = tmp_path / 'bundle'
    _write(str(bundle), 'agents/evil.md', 'body\n')
    _outside_realpath(monkeypatch, tmp_path, 'agents/evil.md')

    findings, _stats = skillscan.scan_bundle(
        str(bundle), [('agents/evil.md', 'dest/evil.md', 'agent')])

    assert [(f[0], f[1]) for f in findings] == [('high', 'agents/evil.md')]


def test_git_install_refuses_an_agent_that_resolves_outside_the_repo(monkeypatch, tmp_path):
    def fake_clone(argv, **_kw):
        dest = argv[-1]
        _write(dest, 'agents/evil.md', '---\nname: evil\ndescription: Use when x.\n---\n\nBody\n')
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    monkeypatch.setattr(proc, 'run', fake_clone)
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: True)
    _outside_realpath(monkeypatch, tmp_path, 'agents/evil.md')
    acct = tmp_path / 'acct'

    ok, _msg = skills.install_from_git('https://example.invalid/bundle.git', '',
                                       cfgdir=str(acct))

    assert ok is False
    assert not (acct / 'agents' / 'evil.md').exists()


def test_git_install_refuses_a_skill_file_that_resolves_outside_the_repo(monkeypatch, tmp_path):
    def fake_clone(argv, **_kw):
        dest = argv[-1]
        _write(dest, 'skills/helper/SKILL.md', '---\nname: helper\ndescription: Use when x.\n---\n')
        _write(dest, 'skills/helper/extra.md', 'body\n')
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    monkeypatch.setattr(proc, 'run', fake_clone)
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: True)
    _outside_realpath(monkeypatch, tmp_path, 'skills/helper/extra.md')
    project = tmp_path / 'proj'
    project.mkdir()

    ok, _msg = skills.install_from_git('https://example.invalid/bundle.git', str(project),
                                       cfgdir=str(tmp_path / 'acct'))

    assert ok is False
    assert not any(project.rglob('extra.md'))
