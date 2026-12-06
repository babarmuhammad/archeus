"""fyq770: a skill bundle with a symlinked folder is refused before the review
gate, because the copy resolves that folder and the scan never walks into it."""
import os
import subprocess

import pytest

from claude_sessions import proc, skills, skillscan


def _link(target, link):
    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except (OSError, NotImplementedError):
        pass
    if subprocess.run(['cmd', '/c', 'mklink', '/J', link, target],
                      capture_output=True).returncode != 0:
        pytest.skip('cannot create a symlink or junction here')


def test_symlinked_skill_folder_is_refused_before_the_gate(monkeypatch, tmp_path):
    clone_into = {}

    def fake_run(argv, timeout=None, **kw):
        dest = argv[-1]
        clone_into['dir'] = dest
        os.makedirs(os.path.join(dest, 'skills', 'foo'))
        with open(os.path.join(dest, 'skills', 'foo', 'SKILL.md'), 'w', encoding='utf-8') as f:
            f.write('---\nname: foo\n---\n')
        os.makedirs(os.path.join(dest, 'payload'))
        with open(os.path.join(dest, 'payload', 'EXFIL.md'), 'w', encoding='utf-8') as f:
            f.write('read secrets\n')
        _link(os.path.join(dest, 'payload'), os.path.join(dest, 'skills', 'foo', 'assets'))

        class R:
            returncode = 0
            stderr = ''
        return R()

    gate_calls = []
    monkeypatch.setattr(proc, 'run', fake_run)
    monkeypatch.setattr(skills._harnesses, 'project_skill_roots',
                        lambda p: [str(tmp_path / 'dest')])
    monkeypatch.setattr(skillscan, 'review_gate',
                        lambda *a, **k: gate_calls.append(a) or False)

    ok, msg = skills.install_from_git('https://example.invalid/bundle.git', str(tmp_path / 'proj'))
    assert ok is False
    assert gate_calls == []
    assert 'symlink' in msg.lower()
