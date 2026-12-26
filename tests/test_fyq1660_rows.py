"""fyq1660 — rows T-3502, T-3505, T-3506, T-3507 (Qwen impl patches, verified by hand).

T-3502 ctxaudit: a `paths:` line with no closing `---` made a rule lazy.
T-3505 search: the id shown for an untitled session (sid[:8]) was not in the haystack.
T-3506 lessons: STALE on base, the confidence reader already guards (control only).
T-3507 connections: an unusable first cache base returned None instead of falling through.

Every path is under tmp_path. Session iterator, disk cache, name lookup and store seams
are replaced; no ~/.claude, no network, no subprocess.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import ctxaudit, search, store, connections, conventions


# ---- T-3502 ---------------------------------------------------------------

def test_unclosed_paths_frontmatter_is_not_lazy():
    text = '---\npaths:\n  - "src/**"\n# no closing marker\nbody\n'
    assert ctxaudit._rule_is_lazy(text) is False


def test_closed_paths_frontmatter_is_lazy():
    text = '---\npaths:\n  - "src/**"\n---\nbody\n'
    assert ctxaudit._rule_is_lazy(text) is True


def test_closed_paths_block_longer_than_the_window_is_still_lazy():
    body = ''.join(f'  - "dir{i}/**"\n' for i in range(15))
    text = '---\npaths:\n' + body + '---\nbody\n'
    assert ctxaudit._rule_is_lazy(text) is True


def test_paths_after_the_closing_marker_is_not_lazy():
    text = '---\ndescription: x\n---\npaths: not frontmatter\n'
    assert ctxaudit._rule_is_lazy(text) is False


# ---- T-3505 ---------------------------------------------------------------

def _patch_search(monkeypatch, tmp_path, rows):
    items = []
    for r in rows:
        ppath = str(tmp_path / r['project'])
        items.append((r['mtime'], ppath, 'enc-' + r['project'], r['sid'], {}, str(tmp_path)))
    names = {r['sid']: r.get('name', '') for r in rows}
    monkeypatch.setattr(search, 'iter_all_sessions', lambda entries, title='', silent=True: iter(items))
    monkeypatch.setattr(search, 'save_disk_cache', lambda: None)
    monkeypatch.setattr(store, 'project_folder', lambda cfgdir, enc: str(tmp_path))
    monkeypatch.setattr(search, 'load_name', lambda folder, sid: names.get(sid, ''))


def test_untitled_session_id_shown_is_in_the_haystack(monkeypatch, tmp_path):
    sid = 'zz9x7q1k-0000-0000-0000-000000000000'
    _patch_search(monkeypatch, tmp_path, [{'sid': sid, 'mtime': 100, 'project': 'alpha'}])
    index, _ = search.build_search_index([])
    assert index[0]['display'] == 'zz9x7q1k'
    assert 'zz9x7q1k' in index[0]['haystack']


# ---- T-3506 (control: already guarded on base) ----------------------------

def test_confidence_reader_zeroes_untrusted_values():
    assert conventions._confidence({'confidence': '0.9'}) == 0
    assert conventions._confidence({'confidence': None}) == 0
    assert conventions._confidence({'confidence': float('nan')}) == 0
    assert conventions._confidence({'confidence': 10 ** 400}) == 0
    assert conventions._confidence({'confidence': 0.8}) == 0.8


# ---- T-3507 ---------------------------------------------------------------

def _cache_seam(monkeypatch, tmp_path):
    def workfile(base, *parts):
        return str(tmp_path.joinpath(*[os.path.basename(base.rstrip('/\\'))] + list(parts)))
    monkeypatch.setattr(connections._store, 'workfile', workfile)
    return workfile


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = 'wb' if isinstance(data, bytes) else 'w'
    with open(path, mode) as f:
        f.write(data)


def test_corrupt_first_cache_falls_through_to_second_base(monkeypatch, tmp_path):
    wf = _cache_seam(monkeypatch, tmp_path)
    pp, pf = str(tmp_path / 'proj'), str(tmp_path / 'folder')
    _write(wf(pp, connections._CACHE_NAME), '{"nodes": [')
    _write(wf(pf, connections._CACHE_NAME), '{"nodes": []}')
    assert connections._load_cache(pp, pf) == {'nodes': []}


def test_non_mapping_first_cache_falls_through_to_second_base(monkeypatch, tmp_path):
    wf = _cache_seam(monkeypatch, tmp_path)
    pp, pf = str(tmp_path / 'proj'), str(tmp_path / 'folder')
    _write(wf(pp, connections._CACHE_NAME), '[1, 2]')
    _write(wf(pf, connections._CACHE_NAME), '{"nodes": []}')
    assert connections._load_cache(pp, pf) == {'nodes': []}


def test_valid_first_cache_wins(monkeypatch, tmp_path):
    wf = _cache_seam(monkeypatch, tmp_path)
    pp, pf = str(tmp_path / 'proj'), str(tmp_path / 'folder')
    _write(wf(pp, connections._CACHE_NAME), '{"nodes": [1]}')
    _write(wf(pf, connections._CACHE_NAME), '{"nodes": []}')
    assert connections._load_cache(pp, pf) == {'nodes': [1]}


def test_corrupt_only_cache_returns_none(monkeypatch, tmp_path):
    wf = _cache_seam(monkeypatch, tmp_path)
    pp, pf = str(tmp_path / 'proj'), str(tmp_path / 'folder')
    _write(wf(pp, connections._CACHE_NAME), '{"nodes": [')
    assert connections._load_cache(pp, pf) is None
