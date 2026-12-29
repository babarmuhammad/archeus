"""T-1495 · Close the test gaps in claude_sessions/workspace.py file fingerprints,
global CLAUDE.md paths, tool count and manifest skeleton (105-181: _sha256_file,
_file_meta, _global_md_paths, _count_tools, _candidate_paths, _empty_manifest).

Source range: ``claude_sessions/workspace.py`` lines 105-181 inclusive at tip
d90db18a. Highest-risk uncovered branches, fingerprint and global-path reads
first (they decide which CLAUDE.md files the status is judged on), then the tool
count, then the skeleton:

 1. workspace.py:105-113  _sha256_file matches hashlib over several 64 KiB chunks;
                          missing path gives ''
                          -> test_sha256_file_matches_hashlib_and_missing_empty
 2. workspace.py:116-124  _file_meta zeroed for None, '' and a directory; present file
                          gives sha, size, mtime -> test_file_meta_absent_and_present
 3. workspace.py:119-124  os.stat failing after isfile gives the zeroed dict
                          -> test_file_meta_stat_failure
 4. workspace.py:131-132  one (account, path) per config dir, in order
                          -> test_global_md_paths_per_account
 5. workspace.py:133-134  all_config_dirs raising gives [('default', ...)]
                          -> test_global_md_paths_fallback_default
 6. workspace.py:137-148  _count_tools: None and '' give 0; rows counted; '---' rows,
                          '| tool' header (any case) skipped; '### ', '- `', '* `' count
                          -> test_count_tools_rows_and_headers
 7. workspace.py:153-159  _candidate_paths order, falsy values skipped
                          -> test_candidate_paths_order_and_falsy
 8. workspace.py:162-180  _empty_manifest keys, schema version, safe_to_launch, and a
                          fresh object on each call -> test_empty_manifest_fresh_each_call

Not kept as tests: the unguarded second call at workspace.py:134 (when both
all_config_dirs and global_claude_md_for raise, the exception escapes), and the
'---' inside a tool name at workspace.py:144 (a data row like 'a---b' is not
counted). No known producer reaches either, and pinning the current result would
enshrine the quirk, not a premise.

Every path is under tmp_path. config functions are faked. No real home, no real
Claude config dir, no subprocess, no network.
"""

import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config, workspace      # noqa: E402


def test_sha256_file_matches_hashlib_and_missing_empty(tmp_path):
    data = os.urandom(200_000)
    p = tmp_path / 'blob.bin'
    p.write_bytes(data)
    assert workspace._sha256_file(str(p)) == hashlib.sha256(data).hexdigest()
    assert workspace._sha256_file(str(tmp_path / 'missing.bin')) == ''


def test_file_meta_absent_and_present(tmp_path):
    absent = {'exists': False, 'sha256': '', 'size': 0, 'mtime': 0}
    assert workspace._file_meta(None) == absent
    assert workspace._file_meta('') == absent
    assert workspace._file_meta(str(tmp_path)) == absent

    p = tmp_path / 'CLAUDE.md'
    p.write_bytes(b'abc')
    meta = workspace._file_meta(str(p))
    assert meta['exists'] is True
    assert meta['sha256'] == hashlib.sha256(b'abc').hexdigest()
    assert meta['size'] == 3
    assert meta['mtime'] == os.stat(str(p)).st_mtime


def test_file_meta_stat_failure(tmp_path, monkeypatch):
    missing = str(tmp_path / 'gone.md')
    monkeypatch.setattr(workspace.os.path, 'isfile', lambda p: True)
    assert workspace._file_meta(missing) == {'exists': False, 'sha256': '',
                                             'size': 0, 'mtime': 0}


def test_global_md_paths_per_account(tmp_path, monkeypatch):
    dirs = [('work', str(tmp_path / 'work')), ('home', str(tmp_path / 'home'))]
    monkeypatch.setattr(config, 'all_config_dirs', lambda: dirs)
    monkeypatch.setattr(config, 'global_claude_md_for', lambda d=None: f'md:{d}')
    assert workspace._global_md_paths() == [
        ('work', f"md:{tmp_path / 'work'}"),
        ('home', f"md:{tmp_path / 'home'}"),
    ]


def test_global_md_paths_fallback_default(monkeypatch):
    def no_dirs():
        raise RuntimeError('config unreadable')

    monkeypatch.setattr(config, 'all_config_dirs', no_dirs)
    monkeypatch.setattr(config, 'global_claude_md_for', lambda d=None: f'md:{d}')
    assert workspace._global_md_paths() == [('default', 'md:None')]


def test_count_tools_rows_and_headers():
    assert workspace._count_tools(None) == 0
    assert workspace._count_tools('') == 0
    md = (
        '| tool | description |\n'
        '|---|---|\n'
        '| TOOL | header in caps |\n'
        '| read | reads files |\n'
        '| write | writes files |\n'
        '### fetch\n'
        '- `ls` lists\n'
        '* `cat` shows\n'
        'plain prose\n'
    )
    assert workspace._count_tools(md) == 5


def test_candidate_paths_order_and_falsy(tmp_path):
    proj = str(tmp_path / 'proj')
    folder = str(tmp_path / 'folder')
    expect_proj = os.path.join(proj, workspace.MANIFEST_DIR, workspace.MANIFEST_NAME)
    expect_folder = os.path.join(folder, workspace.MANIFEST_DIR, workspace.MANIFEST_NAME)
    assert workspace._candidate_paths(proj, folder) == [expect_proj, expect_folder]
    assert workspace._candidate_paths(None, folder) == [expect_folder]
    assert workspace._candidate_paths(proj, None) == [expect_proj]
    assert workspace._candidate_paths(None, None) == []
    assert workspace._candidate_paths('', '') == []


def test_empty_manifest_fresh_each_call():
    m1 = workspace._empty_manifest()
    assert set(m1) == {
        'schema_version', 'generated_at', 'project_path', 'repo', 'source_inputs',
        'file_hashes', 'sessions', 'claude_md_files', 'mcp', 'operations',
        'baseline', 'validation', 'freshness_score', 'safe_to_launch',
    }
    assert m1['schema_version'] == workspace.SCHEMA_VERSION
    assert m1['safe_to_launch'] is True

    m1['file_hashes']['CLAUDE.md'] = {'exists': True}
    m1['repo']['head_sha'] = 'deadbeef'
    m2 = workspace._empty_manifest()
    assert m2 is not m1
    assert m2['file_hashes'] == {}
    assert m2['repo']['head_sha'] == ''
