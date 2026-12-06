"""An unmeasured HEAD or README must not overwrite the stored freshness baseline
with an empty string: an empty baseline reads as "nothing to compare" and
reports the manifest as fresh after any number of commits."""

import copy
from types import SimpleNamespace

import pytest

from claude_sessions import workspace as w


@pytest.fixture
def refresh(monkeypatch, tmp_path):
    state = SimpleNamespace(
        manifest={'operations': {}, 'mcp': {'count': 0, 'servers': []},
                  'baseline': {'head_at_gen': 'old-sha', 'readme_hash': 'old-hash',
                               'sessions_at_gen': 1, 'op': 'memory', 'last_run': 'before'}},
        live={'repo': {'head_sha': ''}, 'file_hashes': {'README.md': {'exists': True, 'sha256': ''}},
              'claude_md_files': [], 'sessions': {'analyzed_count': 3},
              'mcp_ready': False, 'mcp_live': []},
        saved=[])
    monkeypatch.setattr(w, 'load_manifest', lambda *a: copy.deepcopy(state.manifest))
    monkeypatch.setattr(w, '_gather_live', lambda *a: state.live)
    monkeypatch.setattr(w, '_source_inputs', lambda m: {})
    monkeypatch.setattr(w, '_now_iso', lambda: 'now')
    monkeypatch.setattr(w, '_evaluate', lambda m, live: ([], 0, False))
    monkeypatch.setattr(w, 'save_manifest', lambda *a: state.saved.append(copy.deepcopy(a[1])) or True)
    state.run = lambda op='memory': w.update_manifest(str(tmp_path / 'repo'), str(tmp_path / 'p'), op)
    return state


def test_unknown_head_and_unreadable_readme_keep_the_prior_baseline(refresh):
    refresh.run('memory')
    saved = refresh.saved[0]
    assert saved['baseline']['head_at_gen'] == 'old-sha'
    assert saved['baseline']['readme_hash'] == 'old-hash'
    assert saved['operations']['memory']['head_at_gen'] == 'old-sha'


def test_a_missing_readme_still_records_no_hash(refresh):
    refresh.live['file_hashes'] = {'README.md': {'exists': False, 'sha256': ''}}
    refresh.live['repo'] = {'head_sha': 'new-sha'}
    refresh.run('memory')
    assert refresh.saved[0]['baseline']['readme_hash'] == ''
    assert refresh.saved[0]['baseline']['head_at_gen'] == 'new-sha'
