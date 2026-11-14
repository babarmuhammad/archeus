"""Gap probes for claude_sessions/versions.py (T-1844).

Branches the existing version tests (test_versions.py, test_gaps9_versions_*,
test_gaps18_versions_a, test_gaps23_versions_a) do not pin:

- version keys and comparison: _ver_key (versions.py:109-110), _same_version
  (versions.py:698-708), self_status and update_notice comparisons (402, 418);
- CLI output parsing: installed_version (versions.py:113-120);
- registry and PyPI reply shapes: released (versions.py:171-187), self_released
  (versions.py:378-393), with cache files that are lists or lack keys (versions.py:100-106);
- plugin manifests and clone HEAD: _marketplace_entries (versions.py:626-639),
  _entry_version (versions.py:642-663), _clone_head (versions.py:666-695);
- the archeus pyproject reader: _source_version (versions.py:237-254);
- upgrade log tail: _last_update_error (versions.py:571-582);
- console_scripts (versions.py:549-568), start_background_check (versions.py:430-452),
  and the screen text helpers _self_row (versions.py:725-734) and _models_row (versions.py:737-749).

Strict xfails (source defects, each checked by reading the source path and the fake):
- versions.py:110 and :402   a pre-release tag counts as a release part, so 2.0.0-rc.1 is newer than 2.0.0.
- versions.py:705-706        the sha prefix rule also matches semver strings, so 1.10.10 equals 1.10.100.
- versions.py:181-184        a non-object dist-tags raises AttributeError outside the except.
- versions.py:182-183        a non-string entry in versions raises TypeError outside the except.
- versions.py:390            a non-object PyPI info raises AttributeError outside the except.
- versions.py:250-252        a UTF-8 BOM before [project] hides the project table when another table follows.
- versions.py:631-633        a marketplace with no install location is read from the working directory.

Seams: every config dir, home directory and cache path is a tmp_path (HOME and
USERPROFILE too, so expanduser cannot reach the real account). urlopen, proc.run,
threading.Thread, shutil.which and the clock are faked. No subprocess, no socket.
"""

import http.client
import json
import os
import shutil
import sys
import threading
import types
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from claude_sessions import config, netsafe, plugins, proc, versions  # noqa: E402

NOW = 1_800_000_000.0
RELEASES = {'dist-tags': {'latest': '9.9.9', 'stable': '9.9.8'},
            'versions': {'9.9.9': {}, '9.9.8': {}}}
SHA40 = 'a' * 40


class _Resp:
    def __init__(self, body):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self._body


@pytest.fixture(autouse=True)
def _sealed(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    monkeypatch.setattr(config, 'config_dir', str(cfg))
    monkeypatch.setattr(netsafe, 'install', lambda: None)
    monkeypatch.setattr(versions, 'time', types.SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(versions, '_SELF_VER', None)
    monkeypatch.setattr(versions, '_bg_started', False)
    monkeypatch.setattr(config, 'get_claude_exe', lambda: '')
    monkeypatch.setattr(config, 'load_settings', lambda: {})


@pytest.fixture
def env(monkeypatch):
    calls = []

    def serve(body=None, exc=None, raw=None):
        def fake(req, timeout=None):
            calls.append(req.full_url)
            if exc is not None:
                raise exc
            return _Resp(raw if raw is not None else json.dumps(body).encode('utf-8'))
        monkeypatch.setattr(urllib.request, 'urlopen', fake)

    return types.SimpleNamespace(calls=calls, serve=serve)


def _cache(name, obj):
    path = os.path.join(config.config_dir, name)
    with open(path, 'w', encoding='utf-8') as f:
        if isinstance(obj, str):
            f.write(obj)
        else:
            json.dump(obj, f)
    return path


# ── version keys and comparison ───────────────────────────────

def test_a_leading_v_is_dropped_and_parts_are_numbers():
    """versions.py:110 — re.findall takes digit runs, so 'v' and '.' vanish."""
    assert versions._ver_key('v2.10.3') == (2, 10, 3)
    assert versions._ver_key('10.0') == (10, 0)


def test_short_and_long_versions_order_by_tuple_length():
    """versions.py:110 — 1.2 has two parts, 1.2.0 three, so 1.2 sorts first.
    Pins the tuple behaviour; no caller treats 1.2 and 1.2.0 as equal."""
    assert versions._ver_key('1.2') < versions._ver_key('1.2.0') < versions._ver_key('1.2.1')


def test_only_four_numeric_parts_are_compared():
    """versions.py:110 — the `[:4]` slice drops everything after the fourth part."""
    assert versions._ver_key('1.2.3.4.5') == versions._ver_key('1.2.3.4.6') == (1, 2, 3, 4)


@pytest.mark.parametrize('text', ['', 'latest', 'stable', 'x'])
def test_text_without_digits_keys_to_zero(text):
    """versions.py:110 — the `or [0]` fallback for an empty findall."""
    assert versions._ver_key(text) == (0,)


def test_non_string_input_is_a_type_error_not_a_guess():
    """versions.py:110 — re.findall rejects None and ints. Every caller guards
    with `and`/`or` first (versions.py:201, 402, 418), so this is the contract."""
    for bad in (None, 2):
        with pytest.raises(TypeError):
            versions._ver_key(bad)


def test_a_huge_part_compares_as_an_integer_not_as_text():
    """versions.py:110 — int() on the digit run, so no string-order surprise."""
    assert versions._ver_key('99999999999999999999.0.0') > versions._ver_key('9.0.0')


def test_numbers_inside_a_prerelease_tag_sort_numerically():
    """versions.py:110 — rc.2 before rc.10. Works by accident of the digit scan."""
    assert versions._ver_key('2.0.0-rc.2') < versions._ver_key('2.0.0-rc.10')


def test_build_metadata_digits_become_key_parts_today():
    """versions.py:110 — pins current behaviour. SemVer says `+build` must not
    affect precedence; PEP 440 local labels sort after the public version. The
    two ecosystems disagree, so this is not an xfail."""
    assert versions._ver_key('1.0.0+build.5') == (1, 0, 0, 5)
    assert versions._ver_key('1.0.0+build.5') > versions._ver_key('1.0.0')


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: versions.py:110 _ver_key reads the rc digit as a release '
                          'part, so 2.0.0-rc.1 sorts above 2.0.0 and self_status (versions.py:402) '
                          'offers the pre-release to a user already on 2.0.0')
def test_a_prerelease_is_never_newer_than_its_release(env, monkeypatch):
    monkeypatch.setattr(versions, '_SELF_VER', '2.0.0')
    env.serve({'info': {'version': '2.0.0-rc.1'}})
    assert versions.self_status(refresh=True)['update'] is False


@pytest.mark.parametrize('cur, avail, same', [
    ('v4.8.4', '4.8.4', True),
    (' 1.0.0\n', '1.0.0', True),
    ('4.8.4', SHA40, False),
    ('1.0', '', False),
    ('', '1.0', False),
])
def test_same_version_strips_v_and_whitespace_and_refuses_mixed_shapes(cur, avail, same):
    """versions.py:702-708 — strip, lstrip('v'), then the sha prefix rule. A
    semver never prefix-matches a sha, and an empty side is never the same."""
    assert versions._same_version(cur, avail) is same


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: versions.py:705-706 the sha prefix rule (len >= 7 and '
                          'startswith) also applies to semver strings, so installed 1.10.10 '
                          'matches offered 1.10.100 and the plugin is not marked outdated')
def test_a_semver_is_not_the_same_as_a_longer_semver_it_prefixes(tmp_path, monkeypatch):
    root = tmp_path / 'mkt' / '.claude-plugin'
    root.mkdir(parents=True)
    (root / 'marketplace.json').write_text(
        json.dumps({'plugins': [{'name': 'p', 'version': '1.10.100'}]}), encoding='utf-8')
    _plugin_fakes(monkeypatch, tmp_path / 'mkt', version='1.10.10')
    assert versions.plugin_rows()[0]['outdated'] is True


# ── installed_version: CLI output parsing ─────────────────────

def _fake_claude(monkeypatch, result):
    seen = []
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/fake/claude.exe')

    def run(args, timeout=None, **kw):
        seen.append(args)
        return result(args) if callable(result) else result
    monkeypatch.setattr(proc, 'run', run)
    return seen


@pytest.mark.parametrize('stdout, expected', [
    ('\x1b[32m2.1.241\x1b[0m\n', '2.1.241'),
    ('\x1b[1mClaude Code\x1b[0m 2.1.241 (build 9)\r\n', '2.1.241'),
    ('warning: stale cache\nClaude Code 2.1.241\n', '2.1.241'),
    ('2.1.241-beta.1 (x)', '2.1.241-beta.1'),
    ('version 12 and 3.4', ''),
    ('1.2', ''),
    ('', ''),
])
def test_the_version_is_the_first_dotted_triplet_in_the_output(monkeypatch, stdout, expected):
    """versions.py:118-120 — first `\\d+\\.\\d+\\.\\d+[\\w.+-]*` match, ANSI-wrapped
    or after a banner. Anything without three dotted parts is ''."""
    _fake_claude(monkeypatch, types.SimpleNamespace(stdout=stdout))
    assert versions.installed_version() == expected


def test_a_run_that_could_not_start_or_has_no_stdout_is_empty(monkeypatch):
    """versions.py:118-120 — proc.run returns None when the binary cannot run
    (proc.py:69-70); getattr guards the missing stdout."""
    _fake_claude(monkeypatch, None)
    assert versions.installed_version() == ''
    _fake_claude(monkeypatch, types.SimpleNamespace(stdout=None))
    assert versions.installed_version() == ''


def test_no_claude_binary_means_no_process_is_spawned(monkeypatch):
    """versions.py:115-117 — the guard returns before proc.run is reached."""
    seen = _fake_claude(monkeypatch, types.SimpleNamespace(stdout='2.1.241'))
    monkeypatch.setattr(config, 'get_claude_exe', lambda: '')
    assert versions.installed_version() == ''
    assert seen == []


# ── released / self_released: reply and cache shapes ──────────

def test_a_registry_reply_with_a_bom_is_reported_not_parsed(env, monkeypatch):
    """versions.py:174 — decodes utf-8 without 'utf-8-sig', so the BOM reaches
    json.loads and becomes a reported error. plugins._read_json (plugins.py:137)
    strips it. Pinned as the current behaviour; the registry does not send a BOM."""
    env.serve(raw=b'\xef\xbb\xbf' + json.dumps(RELEASES).encode('utf-8'))
    out = versions.released(refresh=True)
    assert out['error'] and out.get('latest', '') == ''


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: versions.py:181-184 dist-tags that is not an object '
                          '(a list or a string) reaches tags.get, which is outside the except')
def test_non_object_dist_tags_are_reported_not_raised(env):
    env.serve({'dist-tags': ['latest'], 'versions': {'1.0.0': {}}})
    out = versions.released(refresh=True)
    assert out['latest'] == ''


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: versions.py:182 sorted(..., key=_ver_key) on a versions '
                          'list holding a non-string raises TypeError outside the except')
def test_a_non_string_entry_in_versions_is_reported_not_raised(env):
    env.serve({'dist-tags': {'latest': '1.0.0'}, 'versions': ['1.0.0', 7]})
    versions.released(refresh=True)


def test_non_string_dist_tag_values_are_stringified_and_missing_ones_empty(env):
    """versions.py:183-184 — str() on each tag, '' when absent."""
    env.serve({'dist-tags': {'latest': 9, 'stable': None}, 'versions': {'9': {}}})
    out = versions.released(refresh=True)
    assert out['latest'] == '9' and out['stable'] == ''


def test_a_cache_file_holding_a_list_is_treated_as_corrupt_and_refetched(env):
    """versions.py:100-106 with jsonstore.load expect=dict (jsonstore.py:28-50):
    a list where a dict belongs is quarantined and the registry is asked again."""
    _cache('archeus-versions.json', '[]')
    env.serve(RELEASES)
    assert versions.released()['latest'] == '9.9.9'
    assert len(env.calls) == 1


def test_a_cache_timestamp_in_the_future_counts_as_fresh_today(env):
    """versions.py:161-164 — `now - fetched` is negative, so it is < TTL. Pins
    current behaviour: a future-dated cache is trusted until the clock catches up."""
    _cache('archeus-versions.json', {'latest': '1.0.0', 'stable': '1.0.0',
                                     'versions': ['1.0.0'], 'fetched': NOW + 10_000})
    assert versions.released()['latest'] == '1.0.0'
    assert env.calls == []


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: versions.py:390 PyPI info that is not an object (a list) '
                          'reaches .get outside the except, so the banner check raises')
def test_a_pypi_info_that_is_not_an_object_is_reported_not_raised(env):
    env.serve({'info': ['1.0.0']})
    out = versions.self_released(refresh=True)
    assert out['latest'] == ''


def test_a_self_cache_without_latest_is_refetched(env):
    """versions.py:374-377 — `fresh` needs a truthy latest, so a bare timestamp
    never counts as an answer."""
    _cache('archeus-self.json', {'fetched': NOW})
    env.serve({'info': {'version': '1.7.0'}})
    assert versions.self_released()['latest'] == '1.7.0'
    assert len(env.calls) == 1


# ── plugin manifests and marketplace entries ──────────────────

def _market(tmp_path, body_bytes, name='m'):
    root = tmp_path / name
    (root / '.claude-plugin').mkdir(parents=True)
    (root / '.claude-plugin' / 'marketplace.json').write_bytes(body_bytes)
    return root


def _plugin_fakes(monkeypatch, root, version='0.9'):
    monkeypatch.setattr(plugins, 'installed', lambda cfg_dir=None: [
        {'key': 'p@m', 'name': 'p', 'marketplace': 'm', 'version': version, 'sha': '',
         'scope': 'user'}])
    monkeypatch.setattr(plugins, 'known_marketplaces', lambda cfg_dir=None: [
        {'name': 'm', 'path': str(root) if root is not None else ''}])


def test_a_bom_and_crlf_marketplace_manifest_is_read(tmp_path, monkeypatch):
    """versions.py:632-633 via plugins._read_json (utf-8-sig, plugins.py:137):
    a Notepad BOM and CRLF line ends both parse."""
    body = b'\xef\xbb\xbf{\r\n"plugins": [\r\n {"name": "p", "version": "1.0"}\r\n]\r\n}\r\n'
    root = _market(tmp_path, body)
    _plugin_fakes(monkeypatch, root)
    row = versions.plugin_rows()[0]
    assert row['available'] == '1.0' and row['outdated'] is True


@pytest.mark.parametrize('body', [
    b'{"plugins": {"p": {"name": "p", "version": "1.0"}}}',
    b'{"plugins": "p"}',
    b'[{"name": "p", "version": "1.0"}]',
    b'{"plugins": [1, "p", null, {"version": "1.0"}]}',
    b'not json at all',
])
def test_manifest_shapes_that_are_not_a_plugin_list_yield_no_offer(tmp_path, monkeypatch, body):
    """versions.py:634 — a dict, string or list top level, a non-dict item and
    unparseable text all give no entry, so the row says "marketplace says nothing"."""
    root = _market(tmp_path, body)
    _plugin_fakes(monkeypatch, root)
    row = versions.plugin_rows()[0]
    assert row['available'] == '' and row['outdated'] is None


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: versions.py:631-633 with a marketplace whose install location '
                          'is missing (plugins.py:155 gives path=\'\'), os.path.join(\'\', ...) '
                          'is a relative path, so the working directory manifest is read')
def test_a_marketplace_without_an_install_location_is_not_read_from_the_working_directory(
        tmp_path, monkeypatch):
    cwd = tmp_path / 'cwd'
    (cwd / '.claude-plugin').mkdir(parents=True)
    (cwd / '.claude-plugin' / 'marketplace.json').write_text(
        json.dumps({'plugins': [{'name': 'p', 'version': '9.0'}]}), encoding='utf-8')
    monkeypatch.chdir(cwd)
    _plugin_fakes(monkeypatch, None)
    assert versions.plugin_rows()[0]['available'] == ''


@pytest.mark.parametrize('entry, expected', [
    ({'source': 'github:x/y'}, ('', '')),
    ({'version': 2}, ('2', '')),
    ({'version': 'v1.2.0', 'source': {'ref': 'v1.2'}}, ('v1.2.0', 'v1.2')),
    ({'source': {'sha': SHA40}}, (SHA40[:12], '')),
    ({'source': {'source': 'npm', 'ref': 'main'}}, ('', 'main')),
])
def test_entry_version_handles_each_source_shape(entry, expected):
    """versions.py:652-663 — a string source is not a dict and offers nothing;
    an integer version is stringified; a sha is cut to twelve; an npm source
    keeps its ref and offers no version."""
    assert versions._entry_version(entry) == expected


def test_a_semver_installed_against_a_sha_offer_is_outdated(tmp_path, monkeypatch):
    """versions.py:698-708 — installed `1.0` and offered sha: not the same thing,
    so the row is outdated, not "current"."""
    root = _market(tmp_path, json.dumps(
        {'plugins': [{'name': 'p', 'source': {'sha': SHA40}}]}).encode('utf-8'))
    _plugin_fakes(monkeypatch, root, version='1.0')
    row = versions.plugin_rows()[0]
    assert row['available'] == SHA40[:12] and row['outdated'] is True


# ── clone HEAD read straight from .git ────────────────────────

def _clone(tmp_path, head, ref_name=None, ref_body=None):
    git = tmp_path / 'clone' / '.git'
    (git / 'refs' / 'heads').mkdir(parents=True)
    (git / 'HEAD').write_bytes(head)
    if ref_name:
        (git / ref_name).write_bytes(ref_body)
    return str(tmp_path / 'clone')


def test_a_crlf_head_and_its_ref_resolve_to_twelve_characters(tmp_path):
    """versions.py:672-684 — text mode translates CRLF and strip() removes the rest."""
    root = _clone(tmp_path, b'ref: refs/heads/main\r\n', 'refs/heads/main',
                  (SHA40 + '\r\n').encode('ascii'))
    assert versions._clone_head(root) == SHA40[:12]


def test_a_detached_crlf_head_is_its_first_twelve_characters(tmp_path):
    """versions.py:675-676 — a bare sha in HEAD is cut to twelve, CRLF gone."""
    root = _clone(tmp_path, (SHA40 + '\r\n').encode('ascii'))
    assert versions._clone_head(root) == SHA40[:12]


# ── archeus pyproject reader ──────────────────────────────────

def _fake_checkout(monkeypatch, tmp_path, body):
    base = tmp_path / 'checkout'
    (base / 'claude_sessions').mkdir(parents=True)
    (base / 'pyproject.toml').write_bytes(body)
    monkeypatch.setattr(versions, '__file__', str(base / 'claude_sessions' / 'versions.py'))
    return base


def test_a_crlf_pyproject_reads_its_project_version(tmp_path, monkeypatch):
    """versions.py:246-253 — open() in text mode turns CRLF into LF, so the
    [project] anchor and the version line both match."""
    _fake_checkout(monkeypatch, tmp_path, (
        b'[build-system]\r\nrequires = []\r\n\r\n[project]\r\nname = "archeus"\r\n'
        b'version = "1.4.2"\r\n'))
    assert versions._source_version() == '1.4.2'


def test_a_version_in_another_table_is_ignored_and_no_project_means_empty(tmp_path, monkeypatch):
    """versions.py:250-254 — a `version` under [tool.x] is outside [project]; with
    no [project] table at all the answer is ''."""
    _fake_checkout(monkeypatch, tmp_path, b'[tool.x]\nversion = "3"\n')
    assert versions._source_version() == ''


def test_a_bom_before_a_bom_free_project_table_still_reads(tmp_path, monkeypatch):
    """versions.py:250-252 — with a BOM and no table after [project], the `^\\[`
    guard finds nothing and the whole text is searched."""
    _fake_checkout(monkeypatch, tmp_path, b'\xef\xbb\xbf[project]\nversion = "2.0"\n')
    assert versions._source_version() == '2.0'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: versions.py:250-252 a UTF-8 BOM (open with utf-8, not '
                          'utf-8-sig, versions.py:246) before [project] stops the ^ anchor '
                          'matching it when another table follows, so the version reads as '
                          '\'\' and the checkout shows no version')
def test_a_bom_before_a_project_table_followed_by_another_table_still_reads(tmp_path, monkeypatch):
    _fake_checkout(monkeypatch, tmp_path, (
        b'\xef\xbb\xbf[project]\nname = "archeus"\nversion = "2.0"\n\n'
        b'[tool.setuptools]\npackages = []\n'))
    assert versions._source_version() == '2.0'


# ── upgrade log tail ──────────────────────────────────────────

def _log(text_or_bytes):
    path = versions._update_log_path()
    data = text_or_bytes if isinstance(text_or_bytes, bytes) else text_or_bytes.encode('utf-8')
    with open(path, 'wb') as f:
        f.write(data)


def test_the_last_error_line_wins_over_earlier_ones():
    """versions.py:579-581 — scans from the end for ERROR / Error / Failed."""
    _log('Collecting x\nERROR: first\nmiddle\nERROR: second\nRequirement already satisfied\n')
    assert versions._last_update_error() == 'ERROR: second'


def test_a_failed_line_is_recognised_and_no_keyword_falls_back_to_the_last_line():
    """versions.py:580-582."""
    _log('Failed to build wheel\nplain tail\n')
    assert versions._last_update_error() == 'Failed to build wheel'
    _log('ok one\nok two\n')
    assert versions._last_update_error() == 'ok two'


def test_undecodable_bytes_in_the_log_do_not_raise():
    """versions.py:575 — errors='replace' keeps the tail readable."""
    _log(b'ok\n\xff\xfe\nlast line\n')
    assert versions._last_update_error() == 'last line'


def test_only_the_last_forty_lines_are_searched():
    """versions.py:576 — an error older than the forty-line tail is not reported."""
    _log('ERROR: old\n' + 'plain\n' * 45)
    assert versions._last_update_error() == 'plain'


def test_an_error_line_is_cut_to_two_hundred_characters():
    """versions.py:581-582."""
    _log('ERROR: ' + 'x' * 300 + '\n')
    assert len(versions._last_update_error()) == 200


def test_a_missing_log_is_empty():
    assert versions._last_update_error() == ''


# ── console scripts, background check, screen text ────────────

def test_console_scripts_names_only_our_exe_and_dedupes(tmp_path, monkeypatch):
    """versions.py:556-568 — only `archeus.exe` (any case), existing, deduped."""
    scripts = tmp_path / 'Scripts'
    scripts.mkdir()
    exe = scripts / 'archeus.exe'
    exe.write_bytes(b'')
    py = tmp_path / 'python.exe'
    py.write_bytes(b'')
    monkeypatch.setattr(sys, 'executable', str(py))
    monkeypatch.setattr(sys, 'argv', [str(exe), 'x'])
    monkeypatch.setattr(shutil, 'which', lambda name: None)
    assert versions.console_scripts() == [os.path.abspath(str(exe))]


def test_an_interpreter_is_never_named_as_a_console_script(tmp_path, monkeypatch):
    """versions.py:565-566 — a locked python.exe must not be handed to the worker."""
    py = tmp_path / 'python.exe'
    py.write_bytes(b'')
    monkeypatch.setattr(sys, 'executable', str(py))
    monkeypatch.setattr(sys, 'argv', [str(py)])
    monkeypatch.setattr(shutil, 'which', lambda name: str(py))
    assert versions.console_scripts() == []


class _FakeThread:
    made = []

    def __init__(self, target=None, daemon=None):
        self.target = target
        _FakeThread.made.append(self)

    def start(self):
        self.target()


def test_background_check_is_off_when_auto_update_is_off(monkeypatch):
    """versions.py:440-441 — 'off' returns before any thread is made."""
    _FakeThread.made = []
    monkeypatch.setattr(threading, 'Thread', _FakeThread)
    monkeypatch.setattr(config, 'load_settings', lambda: {'auto_update': 'off'})
    versions.start_background_check()
    assert _FakeThread.made == []


def test_background_check_starts_one_thread_for_the_whole_process(monkeypatch):
    """versions.py:442-452 — the `_bg_started` latch."""
    _FakeThread.made = []
    seen = []
    monkeypatch.setattr(threading, 'Thread', _FakeThread)
    monkeypatch.setattr(versions, 'self_released', lambda refresh=False: seen.append(1))
    versions.start_background_check()
    versions.start_background_check()
    assert len(_FakeThread.made) == 1 and seen == [1]


def test_a_failing_background_check_is_swallowed(monkeypatch):
    """versions.py:447-450 — a version check must never break archeus."""
    _FakeThread.made = []
    monkeypatch.setattr(threading, 'Thread', _FakeThread)

    def boom(refresh=False):
        raise RuntimeError('network stack gone')
    monkeypatch.setattr(versions, 'self_released', boom)
    versions.start_background_check()
    assert len(_FakeThread.made) == 1


@pytest.mark.parametrize('sst, expect', [
    ({'installed': '', 'error': '', 'update': False, 'current': False, 'latest': ''},
     'version unknown'),
    ({'installed': '1.5.0', 'error': 'timed out', 'update': False, 'current': False,
      'latest': ''}, 'could not reach PyPI'),
    ({'installed': '1.5.0', 'error': '', 'update': True, 'current': False,
      'latest': '2.0.0'}, '2.0.0'),
    ({'installed': '1.5.0', 'error': '', 'update': False, 'current': True,
      'latest': '1.5.0'}, 'up to date'),
    ({'installed': '1.5.0', 'error': '', 'update': False, 'current': False,
      'latest': ''}, '1.5.0'),
])
def test_the_archeus_row_text_for_each_state(sst, expect):
    """versions.py:725-734."""
    assert expect in versions._self_row(sst)


@pytest.mark.parametrize('age, expect', [
    (0, 'just now'), (89.9, 'just now'), (90, '1m ago'), (5399, '89m ago'),
    (5400, '1h ago'), (172799, '47h ago'), (172800, '2d ago'),
])
def test_the_model_freshness_text_changes_at_each_boundary(age, expect):
    """versions.py:744-747 — 90 s, 90 min and 48 h are the rounding edges."""
    row = versions._models_row({'live': True, 'age': age, 'count': 3, 'families': 2})
    assert expect in row


def test_a_model_list_never_fetched_says_so():
    """versions.py:740-742."""
    assert 'not fetched' in versions._models_row({'live': False})
