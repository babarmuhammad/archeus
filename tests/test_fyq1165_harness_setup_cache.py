"""The Harnesses Setup card for Claude Code answers from the version cache and
never waits on the npm registry on the GUI request thread."""
import json
import time
import urllib.request

import pytest

from claude_sessions import config, gui_api, harnesses, netsafe, versions


@pytest.fixture
def cache(monkeypatch, tmp_path):
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    for name in ('ARCHEUS_HOME', 'CLAUDE_CONFIG_DIR'):
        d = tmp_path / name
        d.mkdir()
        monkeypatch.setenv(name, str(d))
    monkeypatch.setattr(config, 'config_dir', str(cfg))
    monkeypatch.setattr(harnesses, 'exe', lambda hid: str(tmp_path / 'claude.exe'))
    monkeypatch.setattr(versions, 'installed_version', lambda: '2.1.240')
    monkeypatch.setattr(netsafe, 'install', lambda: None)
    calls = []

    def offline(req, timeout=None):
        calls.append(req)
        time.sleep(0.05)
        raise OSError('offline')

    monkeypatch.setattr(urllib.request, 'urlopen', offline)
    stale = time.time() - versions.CACHE_TTL - 60
    with open(versions._cache_path(), 'w', encoding='utf-8') as f:
        json.dump({'latest': '2.1.241', 'stable': '2.1.230',
                   'versions': ['2.1.241', '2.1.240'], 'fetched': stale}, f)
    return calls


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: api_harness_setup calls versions.status(), which fetches npm once the '
    'hourly cache is stale. A cache-only entry point in versions.py (fyq1164 owns it) '
    'would fix it; tests/test_fyq1148_versions_skills_fixes.py pins the status() call.'))
def test_the_claude_card_reads_the_cached_latest_without_the_network(cache):
    card = gui_api.api_harness_setup({'hid': harnesses.DEFAULT}, {})
    assert cache == []
    assert card['version'] == '2.1.240'
    assert card['latest'] == '2.1.241'
