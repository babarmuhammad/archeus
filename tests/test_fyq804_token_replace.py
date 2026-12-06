"""The local token write waits out a reader that holds the old file open on
Windows, as write_core_json and config.write_atomic do (Qwen T-2452 F5)."""
import os

from archeus.infra import discovery


def test_a_token_replace_that_is_briefly_refused_still_writes(monkeypatch, tmp_path):
    path = str(tmp_path / 'local-token')
    monkeypatch.setattr(discovery, 'local_token_path', lambda: path)
    monkeypatch.setattr(discovery, 'ensure_run_dir', lambda: None)
    real_replace = os.replace
    refusals = {'left': 2}

    def flaky(src, dst):
        if refusals['left']:
            refusals['left'] -= 1
            raise PermissionError('reader holds the old token open')
        return real_replace(src, dst)
    monkeypatch.setattr(discovery.os, 'replace', flaky)
    discovery.write_local_token('secret-token')
    with open(path, encoding='utf-8') as f:
        assert f.read() == 'secret-token'
