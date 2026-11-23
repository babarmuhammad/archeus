"""T-1534: fetch, retry, render and badge paths of tools/gen_metrics.py (lines 149-250),
with the `_get` retry helper (lines 49-66) reached through remote_facts.

Each test names the source branch whose removal or inversion it catches. urlopen
and time.sleep are faked; no request leaves the process and nothing is written
outside tmp_path.
"""

import importlib.util
import io
import os
import urllib.error
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
GH_BODY = {'stargazers_count': 5, 'forks_count': 1, 'open_issues_count': 2,
           'pushed_at': '2026-11-02T00:00:00Z', 'created_at': '2026-01-03T00:00:00Z'}
PYPI_BODY = {'info': {'version': '1.2.3'}, 'releases': {'1.2.3': [], '1.2.2': []},
             'urls': [{'upload_time_iso_8601': '2026-11-01T10:00:00Z'}]}
STATS_BODY = {'data': {'last_day': 10, 'last_week': 70, 'last_month': 300}}


@pytest.fixture
def metrics(monkeypatch):
    spec = importlib.util.spec_from_file_location(
        'gen_metrics_t1534', os.path.join(ROOT, 'tools', 'gen_metrics.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    def no_network(*a, **k):
        raise AssertionError('network must be faked in this test')
    monkeypatch.setattr(urllib.request, 'urlopen', no_network)
    return mod


def http(code):
    return urllib.error.HTTPError('https://example.invalid/', code, 'status', None, None)


def _router(monkeypatch, metrics, over=None):
    """Answers keyed by host: a body, or an exception to raise. Records every call."""
    answers = {'api.github.com': GH_BODY, 'pypi.org': PYPI_BODY, 'pypistats.org': STATS_BODY}
    answers.update(over or {})
    calls = []

    def get(url, tries=3):
        calls.append(url)
        host = next(h for h in answers if h in url)
        out = answers[host]
        if isinstance(out, Exception):
            raise out
        return out
    monkeypatch.setattr(metrics, '_get', get)
    return calls


def test_pypi_404_is_tolerated_and_pypistats_still_runs(monkeypatch, metrics):
    """Branch gen_metrics.py:166-169: PyPI 404 gives None fields and released '—', and
    the pypistats fetch still runs."""
    calls = _router(monkeypatch, metrics, {'pypi.org': http(404)})
    out = metrics.remote_facts()
    assert (out['pypi_version'], out['releases'], out['released']) == (None, None, '—')
    assert out['dl_day'] == 10
    assert any('pypistats' in c for c in calls)


def test_pypi_500_is_reraised(monkeypatch, metrics):
    """Branch gen_metrics.py:167-168: only a 404 is tolerated, so a 500 propagates."""
    _router(monkeypatch, metrics, {'pypi.org': http(500)})
    with pytest.raises(urllib.error.HTTPError):
        metrics.remote_facts()


def test_empty_urls_gives_a_dash_not_an_index_error(monkeypatch, metrics):
    """Conditional gen_metrics.py:165: an empty `urls` list gives released '—'."""
    _router(monkeypatch, metrics,
            {'pypi.org': {'info': {'version': '1.2.3'}, 'releases': {}, 'urls': []}})
    out = metrics.remote_facts()
    assert (out['released'], out['pypi_version']) == ('—', '1.2.3')


def test_pypistats_404_gives_none_and_500_propagates(monkeypatch, metrics):
    """Branches gen_metrics.py:174-177: pypistats 404 gives three None downloads, other
    statuses propagate."""
    _router(monkeypatch, metrics, {'pypistats.org': http(404)})
    out = metrics.remote_facts()
    assert (out['dl_day'], out['dl_week'], out['dl_month']) == (None, None, None)
    _router(monkeypatch, metrics, {'pypistats.org': http(500)})
    with pytest.raises(urllib.error.HTTPError):
        metrics.remote_facts()


def test_github_404_is_not_tolerated(monkeypatch, metrics):
    """Line gen_metrics.py:150: only PyPI may come back empty, so a GitHub 404 propagates."""
    _router(monkeypatch, metrics, {'api.github.com': http(404)})
    with pytest.raises(urllib.error.HTTPError):
        metrics.remote_facts()


def _fake_open(monkeypatch, metrics, script):
    """urlopen that pops one scripted item per call (an exception is raised)."""
    seen, sleeps = [], []

    def fake(req, timeout=None):
        seen.append(req)
        out = script.pop(0)
        if isinstance(out, Exception):
            raise out
        return out
    monkeypatch.setattr(urllib.request, 'urlopen', fake)
    monkeypatch.setattr(metrics.time, 'sleep', sleeps.append)
    return seen, sleeps


def test_get_retries_429_and_503_with_growing_sleep(monkeypatch, metrics):
    """Loop gen_metrics.py:55-66: 429 and 503 are retried with sleeps of 5 then 10 s, the
    third response is returned as JSON, and the User-Agent is the source's."""
    seen, sleeps = _fake_open(monkeypatch, metrics, [http(429), http(503), io.BytesIO(b'{"ok": 1}')])
    assert metrics._get('https://api.github.com/x') == {'ok': 1}
    assert len(seen) == 3 and sleeps == [5, 10]
    assert seen[0].get_header('User-agent') == 'archeus-docs-metrics'


def test_get_404_is_raised_at_once(monkeypatch, metrics):
    """Branch gen_metrics.py:61-62: a 404 is not retried, so one call and no sleep."""
    seen, sleeps = _fake_open(monkeypatch, metrics, [http(404)])
    with pytest.raises(urllib.error.HTTPError):
        metrics._get('https://api.github.com/x')
    assert len(seen) == 1 and sleeps == []


def test_url_error_on_last_attempt_is_raised_after_three_calls(monkeypatch, metrics):
    """Branch gen_metrics.py:63-65: URLError is retried; the last one raises with no sleep after."""
    err = urllib.error.URLError('down')
    seen, sleeps = _fake_open(monkeypatch, metrics, [err, err, err])
    with pytest.raises(urllib.error.URLError):
        metrics._get('https://api.github.com/x')
    assert len(seen) == 3 and sleeps == [5, 10]


def test_none_values_render_as_dashes_and_sections_stay_in_order(metrics):
    """Branches gen_metrics.py:188-204: a missing PyPI version reads 'not yet published',
    missing counts and dates are '—', the download row is dashes, and the sections keep
    their order (lines 184-225)."""
    facts = {'version': '1.0.0', 'py_files': 3, 'loc': 100, 'tests': 10,
             'docs_pages': 2, 'commits': 5, 'commits_30d': 1}
    text = metrics.render(facts, {})
    assert '| Published on PyPI | not yet published |' in text
    assert '| Latest upload | — |' in text
    assert '| Releases to date | — |' in text
    assert '| Stars | — |' in text
    assert '| Last day | Last week | Last month |\n|---|---|---|\n| — | — | — |' in text
    positions = [text.index(m) for m in ('## Release', '## Downloads',
                                         '## Repository', '## Codebase')]
    assert positions == sorted(positions)


def test_badge_count_is_rewritten_and_keeps_crlf_endings(monkeypatch, metrics, tmp_path, capsys):
    """Branch gen_metrics.py:243-248: `badge/tests-<digits>` takes the new count and the
    README keeps its CRLF line endings (Q250)."""
    readme = tmp_path / 'README.md'
    text = '[![tests](https://img.shields.io/badge/tests-1706-green)](x)\r\nmore\r\n'
    monkeypatch.setattr(metrics, 'README', str(readme))
    monkeypatch.setattr(metrics, '_read', lambda rel: text)
    metrics.write_badge(1800)
    data = readme.read_bytes()
    assert data == text.replace('tests-1706', 'tests-1800').encode('utf-8')
    assert b'\r\n' in data
    assert '1800' in capsys.readouterr().out


def test_badge_without_a_match_writes_nothing(monkeypatch, metrics, tmp_path, capsys):
    """Early return gen_metrics.py:244-245: no badge means no write and no print."""
    readme = tmp_path / 'README.md'
    monkeypatch.setattr(metrics, 'README', str(readme))
    monkeypatch.setattr(metrics, '_read', lambda rel: 'no badge here\n')
    metrics.write_badge(1800)
    assert not readme.exists()
    assert capsys.readouterr().out == ''


def test_badge_reads_repo_relative_readme_and_writes_module_path(monkeypatch, metrics, tmp_path):
    """Lines gen_metrics.py:242 and 246: the read is `_read('README.md')` and the write
    goes to the module-level README path."""
    readme = tmp_path / 'out.md'
    seen = []

    def read(rel):
        seen.append(rel)
        return 'badge/tests-1-x\n'
    monkeypatch.setattr(metrics, 'README', str(readme))
    monkeypatch.setattr(metrics, '_read', read)
    metrics.write_badge(7)
    assert seen == ['README.md']
    assert readme.read_text(encoding='utf-8') == 'badge/tests-7-x\n'
