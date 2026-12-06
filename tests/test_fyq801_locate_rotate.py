"""fyq801 (Qwen T-2450 #9, T-2448 #5): a relative session dir is never a containment root;
a denial that was appended is reported as recorded even when housekeeping rotation fails."""

import json
import os

from archeus.harnesses import sessions
from claude_sessions import automode, pi


def test_pi_locate_refuses_a_session_dir_that_is_not_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    os.makedirs('rel', exist_ok=True)
    with open(os.path.join('rel', 's3.jsonl'), 'w', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'session', 'id': 's3', 'cwd': str(tmp_path / 'app')}) + '\n')
    monkeypatch.setattr(pi, '_dir_for', lambda folder: 'rel')
    monkeypatch.setattr(pi, 'transcript_path', lambda folder, ref: os.path.join('rel', 's3.jsonl'))
    assert sessions.PiSessions().locate('s3', str(tmp_path), str(tmp_path / 'app')) is None


def test_a_denial_appended_before_a_failed_rotation_is_reported_recorded(tmp_path, monkeypatch):
    monkeypatch.setattr(automode, '_rotate', lambda path: False)   # _rotate reports its own failure as False
    assert automode.record(str(tmp_path), 'Bash', 'git push --force', 'Blocked') is True
    from claude_sessions import store
    with open(os.path.join(store.workdir(str(tmp_path)), "denied.jsonl"), encoding="utf-8") as f:
        assert 'git push --force' in f.read()


def test_a_mutation_timeout_env_that_is_not_whole_seconds_exits_with_its_name(monkeypatch):
    import importlib.util
    import pytest
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    monkeypatch.setenv('MUTATE_TIMEOUT_S', '1e3')
    spec = importlib.util.spec_from_file_location('mutate_p11_fyq801', os.path.join(root, 'tools', 'mutate_p11.py'))
    mp = importlib.util.module_from_spec(spec)
    with pytest.raises(SystemExit, match='MUTATE_TIMEOUT_S'):
        spec.loader.exec_module(mp)
