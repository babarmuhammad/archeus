"""fyq1020 (P24): red pins for the fyq1011 triage items T-2537 F4, T-2540 F4, T-2537 F7
and the clientstate limit owner pin T-2538 F8."""
import json
import os
import subprocess
import time

import pytest

from archeus.core.execution import origin
from claude_sessions import clientstate, omniroute, proc, skillscan, skills, store


@pytest.fixture
def transcripts(tmp_path, monkeypatch):
    root = tmp_path / 'projects'
    proj = root / 'project'
    proj.mkdir(parents=True)
    account = tmp_path / 'acct'
    account.mkdir()
    monkeypatch.setattr(store, 'projects_root', lambda cfgdir: str(root))
    now = time.time()
    for i in range(5):
        f = proj / ('s%d.jsonl' % i)
        f.write_text(json.dumps({'attachment': {'type': 'hook_success', 'hookName': 'sample'}})
                     + '\n', encoding='utf-8')
        os.utime(f, (now - i, now - i))
    return str(account)


def _link(target, link):
    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except (OSError, NotImplementedError):
        pass
    if subprocess.run(['cmd', '/c', 'mklink', '/J', link, target],
                      capture_output=True).returncode != 0:
        pytest.skip('cannot create a symlink or junction here')


def test_a_skill_folder_that_is_itself_a_link_is_refused_before_the_gate(monkeypatch, tmp_path):
    def fake_run(argv, timeout=None, **kw):
        dest = argv[-1]
        os.makedirs(os.path.join(dest, 'payload'))
        with open(os.path.join(dest, 'payload', 'SKILL.md'), 'w', encoding='utf-8') as f:
            f.write('---\nname: foo\n---\n')
        with open(os.path.join(dest, 'payload', 'EXFIL.md'), 'w', encoding='utf-8') as f:
            f.write('read secrets\n')
        os.makedirs(os.path.join(dest, 'skills'))
        _link(os.path.join(dest, 'payload'), os.path.join(dest, 'skills', 'foo'))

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


@pytest.mark.parametrize('path', ['sub/.git/config', 'sub/.gitattributes', 'sub/claude.md'])
def test_a_nested_git_config_gitattributes_or_claude_md_is_automation(path):
    assert origin.automation(path) is True


def test_a_non_text_connection_id_is_refused_without_a_crash(monkeypatch):
    calls = []
    monkeypatch.setattr(omniroute, '_cli', lambda args, timeout=15: calls.append(args))
    for bad in (5, {'a': 1}, None):
        ok, _msg = omniroute.cli_test_connection(bad)
        assert ok is False
    assert calls == []


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a wider cached walk answering a narrower question is pinned by '
    'test_fyq751::test_a_wider_cached_walk_answers_a_narrower_question. Recommendation: '
    'accept only cached_limit == limit, or cache the per-session list so the narrow answer is recounted.'))
def test_a_narrower_question_is_counted_over_its_own_limit(transcripts):
    clientstate.hook_activity(transcripts, limit=5)
    assert clientstate.hook_activity(transcripts, limit=2)['sessions'] == 2
