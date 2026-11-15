"""T-1998: probes for claude_sessions netsafe, denygen, lexical, hookrules, models and repos.

Source slice (worktree pv20-fye4): claude_sessions/netsafe.py (:20-45), denygen.py
(:50-102), lexical.py (:23-66), hookrules.py (:37-40), models.py (:94-198, :132-174,
:201-214, :287-304), repos.py (:205-233, :258-309, :331-348).

Seams: every file lives under tmp_path, the config dir and the models cache are
redirected there, git is an in-process fake, urlopen is a fake response, and no
socket or subprocess is opened. Redirect probes build urllib Requests and call
SameOriginRedirect.redirect_request directly, so nothing leaves the process.
"""

import io
import json
import math
import os
import time
import urllib.request

import pytest

from claude_sessions import config, denygen, hookrules, lexical, models, netsafe, repos

CRED = {'Authorization': 'Bearer SYNTH'}


def _redirect(headers, url, new):
    req = urllib.request.Request(url, headers=headers)
    return netsafe.SameOriginRedirect().redirect_request(req, None, 302, 'Found', {}, new)


def test_a_bracketed_ipv6_host_with_the_default_port_is_the_same_origin():
    assert _redirect(CRED, 'https://[::1]/x', 'https://[::1]:443/y') is not None


def test_a_userinfo_trick_names_the_real_host_and_is_refused():
    assert _redirect(CRED, 'https://a.example/x', 'https://a.example@evil.example/y') is None


def test_an_ipv4_mapped_ipv6_host_is_not_the_same_origin_as_its_ipv4_form():
    assert _redirect(CRED, 'https://[::ffff:127.0.0.1]/x', 'https://127.0.0.1/y') is None


def test_a_decimal_ip_spelling_of_the_same_host_is_refused_not_trusted():
    assert _redirect(CRED, 'https://127.0.0.1/x', 'https://2130706433/y') is None


def test_a_trailing_dot_host_is_a_different_origin_and_is_refused():
    assert _redirect(CRED, 'https://a.example/x', 'https://a.example./y') is None


def test_a_percent_encoded_or_nul_host_is_a_different_origin_and_is_refused():
    assert _redirect(CRED, 'https://a.example/x', 'https://a%2eexample/y') is None
    assert _redirect(CRED, 'https://a.example/x', 'https://a.example\x00.evil/y') is None


def test_a_credential_header_in_any_case_is_still_held_back():
    headers = {'AUTHORIZATION': 'Bearer SYNTH'}
    assert _redirect(headers, 'https://a.example/x', 'https://evil.example/y') is None


def test_a_credential_redirect_to_a_file_or_ftp_url_is_refused():
    assert _redirect(CRED, 'https://a.example/x', 'file:///etc/passwd') is None
    assert _redirect(CRED, 'https://a.example/x', 'ftp://a.example/y') is None


def test_scan_heavy_proposes_nothing_for_a_missing_project(tmp_path):
    assert denygen.scan_heavy(str(tmp_path / 'absent')) == []


def test_merge_deny_into_a_path_that_is_a_file_returns_none_and_keeps_the_file(tmp_path):
    f = tmp_path / 'notadir.txt'
    f.write_text('keep me', encoding='utf-8')
    assert denygen.merge_deny(str(f), ['Read(**/x)']) is None
    assert f.read_text(encoding='utf-8') == 'keep me'


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/denygen.py:77 merge_deny('') resolves '' to the process cwd and "
    "writes .claude/settings.json there; scan_heavy (:34-35) refuses an empty path"))
def test_merge_deny_refuses_an_empty_project_path_rather_than_writing_to_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert denygen.merge_deny('', ['Read(node_modules/**)']) is None


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/denygen.py:50-58 scan_heavy skips a symlink named like a heavy dir "
    "(is_dir/is_file with follow_symlinks=False), so Read(node_modules/**) is never proposed "
    "for a node_modules that is a link to a heavy tree"))
def test_a_symlinked_heavy_dir_is_still_proposed_for_a_deny_rule(tmp_path):
    proj = tmp_path / 'proj'
    target = tmp_path / 'elsewhere' / 'big'
    proj.mkdir()
    target.mkdir(parents=True)
    (target / 'blob.js').write_text('x', encoding='utf-8')
    try:
        os.symlink(str(target), str(proj / 'node_modules'), target_is_directory=True)
    except OSError:
        pytest.skip('symlinks need a privilege this host does not grant')
    assert ('Read(node_modules/**)' in [p for p, _ in denygen.scan_heavy(str(proj))])


def test_tokenize_splits_on_nul_and_keeps_both_words():
    assert lexical.tokenize('foo\x00bar') == {'foo', 'bar'}


def test_tokenize_ignores_quotes_and_backslash_escapes_as_word_material():
    assert lexical.tokenize('"quoted \\"esc\\" \\n"') == {'quoted', 'esc', 'n'}


def test_tokenize_of_none_or_empty_is_the_empty_set():
    assert lexical.tokenize(None) == set()
    assert lexical.tokenize('') == set()


def test_tokenize_of_a_very_long_input_returns_the_words_without_hanging():
    long = 'a' * 1_000_000 + ' tail'
    assert lexical.tokenize(long) == {'a' * 1_000_000, 'tail'}


def test_tokens_estimate_of_none_and_empty_is_one():
    assert lexical.tokens_estimate(None) == 1
    assert lexical.tokens_estimate('') == 1


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/lexical.py:65 idf() clamps n with max(1, n) but lets an infinite n "
    "through, so the weight is inf and bm25 scores become inf"))
def test_an_infinite_document_count_does_not_produce_an_infinite_idf():
    assert math.isfinite(lexical.idf({'x': 1}, math.inf)['x'])


def test_the_stdin_reader_decodes_a_utf8_bom_and_non_ascii_bytes():
    raw = io.TextIOWrapper(io.BytesIO(b'\xef\xbb\xbf{"a": "\xc3\xa9"}'), encoding='cp1252')
    assert hookrules.read_stdin_json(raw) == {'a': 'é'}


def test_the_stdin_reader_accepts_a_text_only_stream():
    assert hookrules.read_stdin_json(io.StringIO('{"x": 1}')) == {'x': 1}


def test_the_stdin_reader_refuses_empty_and_non_utf8_input_with_a_value_error():
    def stdin(raw):
        return io.TextIOWrapper(io.BytesIO(raw), encoding='cp1252')

    with pytest.raises(ValueError):
        hookrules.read_stdin_json(stdin(b''))
    with pytest.raises(ValueError):
        hookrules.read_stdin_json(stdin(b'{"a": "\xe9"}'))


@pytest.fixture
def cache(monkeypatch, tmp_path):
    path = tmp_path / 'archeus-models.json'
    monkeypatch.setattr(models, '_cache_path', lambda: str(path))
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(models, '_token', lambda: '')
    return path


def _row(mid, family='haiku'):
    return {'id': mid, 'family': family, 'created': '2026-01-01', 'label': mid}


def _seed(path, models_value, fetched):
    path.write_text(json.dumps({'models': models_value, 'fetched': fetched}), encoding='utf-8')


def test_num_reads_a_plain_int_float_or_numeric_string_and_turns_nan_into_zero():
    assert models._num(7) == 7
    assert models._num('12') == 12
    assert models._num(float('nan')) == 0
    assert models._num('lots') == 0


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:97 _num(inf) calls int(inf), which raises OverflowError; "
    "the except at :98 only catches TypeError and ValueError"))
def test_num_turns_infinity_into_zero_instead_of_raising():
    assert models._num(float('inf')) == 0


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:97 _num(True) returns 1: a JSON boolean is accepted as a "
    "token count"))
def test_num_refuses_a_boolean_as_a_count():
    assert models._num(True) == 0


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:144 a cached 'fetched' in the future gives a negative age, "
    "so the catalogue reads as fresh until the clock catches up and is never refetched"))
def test_a_cache_stamped_in_the_future_is_not_treated_as_fresh(cache, monkeypatch):
    _seed(cache, [_row('claude-haiku-4-5')], time.time() + 10 ** 9)
    calls = []
    monkeypatch.setattr(models, '_token', lambda: calls.append(1) or '')
    models.fetch()
    assert calls, 'a future-stamped cache was taken as fresh and no refresh was tried'


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:296-301 status() takes an infinite 'fetched' as-is, so "
    "'age' is -inf"))
def test_status_age_is_finite_for_an_infinite_fetched_stamp(cache):
    _seed(cache, [_row('claude-haiku-4-5')], float('inf'))
    assert math.isfinite(models.status()['age'])


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:177-181 catalogue() checks only that models is a non-empty "
    "list, so a non-dict entry reaches roster() at :195 and raises TypeError"))
def test_a_non_object_model_entry_in_the_cache_is_skipped_by_the_roster(cache):
    _seed(cache, ['junk'], 0)
    assert models.roster() == []


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:210 _pins iterates project_defaults with .items() and "
    "raises AttributeError when settings hold a list there"))
def test_a_non_mapping_project_defaults_in_settings_does_not_break_retired_pins(cache, monkeypatch):
    _seed(cache, [_row('claude-haiku-4-5')], 0)
    monkeypatch.setattr(config, 'load_settings', lambda: {'project_defaults': ['x']})
    assert models.retired_pins() == []


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:117 _row calls .get on capabilities, so a list there raises "
    "AttributeError from fetch(), which only wraps the request in its try"))
def test_a_malformed_capabilities_field_in_the_api_answer_does_not_abort_the_fetch(cache, monkeypatch):
    body = json.dumps({'data': [{'id': 'claude-haiku-4-5', 'capabilities': ['effort']}]}).encode()

    class _Resp:
        def read(self):
            return body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(models, '_token', lambda: 'SYNTH')
    monkeypatch.setattr(urllib.request, 'urlopen', lambda req, timeout=0: _Resp())
    out = models.fetch(refresh=True)
    assert [r['id'] for r in out['models']] == ['claude-haiku-4-5']


def _repo(tmp_path):
    repo = tmp_path / 'repo'
    (repo / '.git').mkdir(parents=True)
    return repo


@pytest.fixture
def cache_dir(monkeypatch, tmp_path):
    d = tmp_path / 'config'
    d.mkdir()
    monkeypatch.setattr(config, 'config_dir', str(d))
    return d


def _key(p):
    return os.path.normcase(os.path.abspath(str(p)))


def _seed_repo_state(cache_dir, repo, at):
    entry = {'dirty': 0, 'ahead': 0, 'behind': 0, 'head': '', 'at': at, 'idx': 0}
    (cache_dir / 'archeus-repostate.json').write_text(
        json.dumps({'repos': {_key(repo): entry}, 'roots': {}}), encoding='utf-8')


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/repos.py:296 state() trusts a cached 'at' in the future: "
    "time.time() - at is negative, so the entry is fresh and git is never re-run"))
def test_a_repo_state_stamped_in_the_future_is_refreshed(tmp_path, cache_dir, monkeypatch):
    repo = _repo(tmp_path)
    _seed_repo_state(cache_dir, repo, time.time() + 10 ** 9)
    calls = []
    monkeypatch.setattr(repos, '_git', lambda *a, **k: calls.append(a) or '')
    repos.state(str(repo), refresh=True)
    assert calls, 'a future-stamped repo state was taken as fresh'


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/repos.py:296 state() accepts a cached 'at' of Infinity (json "
    "Infinity is a float): the entry never goes stale and git is never re-run"))
def test_a_repo_state_stamped_with_infinity_is_refreshed(tmp_path, cache_dir, monkeypatch):
    repo = _repo(tmp_path)
    _seed_repo_state(cache_dir, repo, float('inf'))
    calls = []
    monkeypatch.setattr(repos, '_git', lambda *a, **k: calls.append(a) or '')
    repos.state(str(repo), refresh=True)
    assert calls, 'an infinitely stamped repo state was taken as fresh'


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/repos.py:337 summary() trusts a roots entry stamped in the future and "
    "never walks the tree again"))
def test_a_repo_list_stamped_in_the_future_is_walked_again(tmp_path, cache_dir, monkeypatch):
    root = tmp_path / 'root'
    root.mkdir()
    (cache_dir / 'archeus-repostate.json').write_text(json.dumps({
        'repos': {}, 'roots': {_key(root): {'at': time.time() + 10 ** 9, 'list': []}}}),
        encoding='utf-8')
    walks = []
    monkeypatch.setattr(repos, 'find_git_repos', lambda r, **k: walks.append(r) or [])
    repos.summary(str(root))
    assert walks, 'a future-stamped repo list was reused without a walk'


def test_fields_reads_branch_ab_and_counts_only_non_header_lines(tmp_path, monkeypatch):
    out = ('# branch.oid abcdef1234567890\n'
           '# branch.ab +2 -3\n'
           ' M a.py\n'
           '?? b.txt\n')
    monkeypatch.setattr(repos, '_git', lambda *a, **k: out)
    got = repos._fields(str(tmp_path))
    assert got == {'dirty': 2, 'ahead': 2, 'behind': 3, 'head': 'abcdef12'}


def test_a_linked_worktree_with_a_relative_gitdir_is_classified_and_reads_its_branch(tmp_path):
    real = tmp_path / 'real' / '.git' / 'worktrees' / 'wt'
    real.mkdir(parents=True)
    (real / 'HEAD').write_text('ref: refs/heads/feature/x\n', encoding='utf-8')
    wt = tmp_path / 'wt'
    wt.mkdir()
    (wt / '.git').write_text('gitdir: ../real/.git/worktrees/wt\n', encoding='utf-8')
    assert repos.classify(str(wt)) == 'worktree'
    assert repos.head_branch(str(wt)) == 'feature/x'
