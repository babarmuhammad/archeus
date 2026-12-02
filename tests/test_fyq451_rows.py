"""Round 56 builder fyq451: status hook state write on Windows, indexnow per-host failure."""
import contextlib
import http.client
import importlib.util
import io
import json
import os
from pathlib import Path

import pytest

from claude_sessions import status_hook

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    return tmp_path / 'claude'


def test_state_is_written_when_a_reader_refuses_the_replace(cfg, monkeypatch):
    # Windows: a reader holding the state file open makes os.replace raise PermissionError;
    # the write must still land (before the fix the state was dropped and the badge stayed stale)
    def refuse(src, dst):
        raise PermissionError(13, 'the file is in use', dst)
    monkeypatch.setattr(status_hook.os, 'replace', refuse)
    status_hook.handle({'session_id': 's1', 'hook_event_name': 'UserPromptSubmit'})
    path = cfg / status_hook.DIRNAME / 's1.json'
    assert json.loads(path.read_text(encoding='utf-8'))['state'] == status_hook.WORKING
    assert not list((cfg / status_hook.DIRNAME).glob('*.tmp'))


_spec = importlib.util.spec_from_file_location('indexnow', ROOT / 'tools' / 'indexnow.py')
ix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ix)


def test_a_malformed_sitemap_on_one_host_does_not_stop_the_next_host(monkeypatch):
    # a BadStatusLine from a broken sitemap is an HTTPException, not an OSError: before the fix
    # it escaped main and the second host was never checked
    def urls(host):
        if host == 'a.example':
            raise http.client.BadStatusLine('garbage')
        return ['https://b.example/x']
    monkeypatch.setattr(ix, 'HOSTS', ('a.example', 'b.example'))
    monkeypatch.setattr(ix, 'key_is_served', lambda host: True)
    monkeypatch.setattr(ix, 'urls_for', urls)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        ix.main([])
    assert 'b.example: 1 URLs' in out.getvalue()
    assert 'a.example: sitemap FAILED' in out.getvalue()
