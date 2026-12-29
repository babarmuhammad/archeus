import os
import types

from claude_sessions import proc
from claude_sessions import skills
from claude_sessions import skillscan


def test_install_refuses_an_agent_over_the_scan_size_cap_before_the_review(tmp_path, monkeypatch):
    gate_calls = []

    def fake_run(args, **kw):
        dest = args[-1]
        os.makedirs(os.path.join(dest, 'agents'))
        with open(os.path.join(dest, 'agents', 'big.md'), 'w', encoding='utf-8') as f:
            f.write('a' * (skillscan._MAX_BYTES + 1))
        return types.SimpleNamespace(returncode=0, stdout='', stderr='')

    monkeypatch.setattr(proc, 'remote_url_ok', lambda url: True)
    monkeypatch.setattr(proc, 'run', fake_run)
    monkeypatch.setattr(skillscan, 'review_gate',
                        lambda *a, **k: gate_calls.append(a) or False)

    ok, msg = skills.install_from_git('https://example.invalid/repo.git',
                                      str(tmp_path / 'proj'),
                                      cfgdir=str(tmp_path / 'cfg'))

    assert ok is False
    assert gate_calls == []
    assert 'big.md' in msg
