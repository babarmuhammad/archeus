"""R52 probes for the non-mutation tools that parse outside input: tools/claude_tool_drift.py
(the init line the CLI prints), tools/check_site_seo.py (JSON-LD shapes), tools/check_wheel.py
(asset references in index.html) and tools/gen_api_docs.py (--check on a stale, missing or
CRLF target). Covered already by tests/test_gaps18_tool_drift.py, test_gaps19_seo_check.py,
test_check_wheel.py and tests/v1/contract/test_api_generated.py: the exit contract, the
unparseable JSON-LD, the graph list, and the generated files' currency. Fixtures live in
tmp_path; the Popen used by the drift probe is a fake, so no CLI runs.
"""

import importlib.util
import os
import pathlib
import zipfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]


def _load(name):
    spec = importlib.util.spec_from_file_location('r52_' + name, ROOT / 'tools' / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


drift = _load('claude_tool_drift')
seo = _load('check_site_seo')
wheel = _load('check_wheel')
gen = _load('gen_api_docs')


# ── claude_tool_drift._init: the init line from the CLI ─────────────────────

class _Sink:
    def write(self, data):
        pass

    def close(self):
        pass


def _fake_cli(monkeypatch, lines):
    class Popen:
        def __init__(self, argv, **kw):
            self.stdin = _Sink()
            self.stdout = list(lines)
    monkeypatch.setattr(drift.subprocess, 'Popen', Popen)
    monkeypatch.setattr(drift.proc, 'kill_tree', lambda p: None)


def test_a_malformed_init_line_is_no_init_event(tmp_path, monkeypatch):
    _fake_cli(monkeypatch, [b'{"type":"system","subtype":"init", oops\n'])
    assert drift._init('claude', str(tmp_path), [], 1) is None


def test_a_well_formed_init_line_is_returned(tmp_path, monkeypatch):
    _fake_cli(monkeypatch, [b'{"type":"system","subtype":"init","tools":["Bash"]}\n'])
    assert drift._init('claude', str(tmp_path), [], 1) == {'type': 'system', 'subtype': 'init',
                                                          'tools': ['Bash']}


# ── check_site_seo._check: JSON-LD shapes that are valid JSON ───────────────

_PAGE = ('<h1>Only</h1><link rel="canonical" href="https://example.invalid/p">'
         '<meta name="description" content="%s">'
         '<meta property="og:title" content="t"><meta property="og:description" content="d">'
         '<meta property="og:url" content="https://example.invalid/p">'
         '<meta property="og:image" content="https://example.invalid/i.png">'
         '<meta name="twitter:card" content="summary"><meta name="twitter:image" content="i">'
         '<script type="application/ld+json">%s</script>')
_DESC = 'A description long enough to be a search snippet, written as plain prose here.'


def _check_html(tmp_path, ld, types=('Person',)):
    page = tmp_path / 'p.html'
    page.write_text(_PAGE % (_DESC, ld), encoding='utf-8')
    problems = []
    seo._check(str(page), str(tmp_path), types, problems, images=False)
    return problems


def test_a_jsonld_block_that_is_a_number_is_reported_not_a_crash(tmp_path):
    problems = _check_html(tmp_path, '5')
    assert any('JSON-LD is missing Person' in p for p in problems)


def test_a_jsonld_node_with_a_list_of_types_counts_each_type(tmp_path):
    ld = '{"@type":["Person","WebSite"],"name":"Ada"}'
    problems = _check_html(tmp_path, ld, types=('Person', 'WebSite'))
    assert problems == []


def test_a_jsonld_node_with_one_type_and_a_name_passes(tmp_path):
    assert _check_html(tmp_path, '{"@type":"Person","name":"Ada"}') == []


# ── check_wheel.check_archive: asset references in index.html ───────────────

def _wheel(path, html, extra):
    names = {'archeus/api/static/index.html': html,
             'archeus/api/static/sw.js': '',
             'archeus/api/static/manifest.webmanifest': '{"icons": []}'}
    names.update(extra)
    with zipfile.ZipFile(path, 'w') as z:
        for name, body in names.items():
            z.writestr(name, body)
    return str(path)


def test_a_single_quoted_asset_reference_is_checked_like_a_double_quoted_one(tmp_path):
    html = "<script type='module' src='/assets/app.js'></script>"
    path = _wheel(tmp_path / 'ok.whl', html,
                  {'archeus/api/static/assets/app.js': 'console.log(1)'})
    assert wheel.check_archive(path) == ['app.js']


def test_a_referenced_asset_the_wheel_lacks_is_refused(tmp_path):
    html = '<script type="module" src="/assets/app.js"></script>'
    path = _wheel(tmp_path / 'bad.whl', html, {})
    with pytest.raises(AssertionError, match='assets the wheel lacks'):
        wheel.check_archive(path)


# ── gen_api_docs --check: stale, missing, CRLF and exact targets ────────────

@pytest.fixture
def one_output(tmp_path, monkeypatch):
    target = tmp_path / 'out' / 'api.md'
    monkeypatch.setattr(gen, 'ROOT', str(tmp_path))
    monkeypatch.setattr(gen, 'OUTPUTS', [(str(target), lambda: 'line one\nline two\n')])
    return target


def test_check_passes_an_exact_target(one_output, capsys):
    one_output.parent.mkdir()
    one_output.write_bytes(b'line one\nline two\n')
    assert gen.main(['--check']) == 0
    assert 'current' in capsys.readouterr().out


def test_check_accepts_a_crlf_target_as_current(one_output, capsys):
    one_output.parent.mkdir()
    one_output.write_bytes(b'line one\r\nline two\r\n')
    assert gen.main(['--check']) == 0


def test_check_refuses_a_stale_target_and_names_it(one_output, capsys):
    one_output.parent.mkdir()
    one_output.write_bytes(b'line one\nline three\n')
    assert gen.main(['--check']) == 1
    assert 'out/api.md is out of date' in capsys.readouterr().out


def test_check_refuses_a_missing_target(one_output, capsys):
    assert gen.main(['--check']) == 1
    assert 'out of date' in capsys.readouterr().out


def test_regeneration_writes_lf_and_the_target_is_then_current(one_output, capsys):
    assert gen.main([]) == 0
    assert one_output.read_bytes() == b'line one\nline two\n'
    assert gen.main(['--check']) == 0


# ── tools/gen_metrics.py: source files and roots outside the usual shape ────

metrics = _load('gen_metrics')


@pytest.fixture
def repo(monkeypatch, tmp_path):
    monkeypatch.setattr(metrics, 'ROOT', str(tmp_path))
    monkeypatch.setattr(metrics, '_git', lambda *a: '')
    monkeypatch.setattr(metrics, '_collected_tests', lambda: 0)
    return tmp_path


def _put(root, rel, data):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


@pytest.mark.xfail(strict=True, reason='tools/gen_metrics.py:109, a byte-order mark before the '
                   'version line hides it from the ^version regex, so repo_facts raises '
                   'AttributeError on a pyproject.toml that a Windows editor saved with a BOM')
def test_a_pyproject_saved_with_a_byte_order_mark_still_gives_its_version(repo):
    _put(repo, 'pyproject.toml', b'\xef\xbb\xbfversion = "9.9.9"\n')
    assert metrics.repo_facts()['version'] == '9.9.9'


@pytest.mark.xfail(strict=True, reason='tools/gen_metrics.py:124-126, a repository without a '
                   'docs/ folder makes os.listdir raise FileNotFoundError; it should count zero '
                   'pages')
def test_a_missing_docs_folder_counts_zero_pages(repo):
    _put(repo, 'pyproject.toml', b'version = "1.0"\n')
    assert metrics.repo_facts()['docs_pages'] == 0


def test_missing_source_roots_are_skipped_not_fatal(repo):
    _put(repo, 'pyproject.toml', b'version = "1.0"\n')
    _put(repo, 'docs/index.md', b'# x\n')
    facts = metrics.repo_facts()
    assert (facts['py_files'], facts['loc'], facts['docs_pages']) == (0, 0, 1)


def test_crlf_and_latin1_sources_are_counted_by_line_not_by_decoding(repo):
    _put(repo, 'pyproject.toml', b'version = "1.0"\n')
    _put(repo, 'tests/test_crlf.py', b'def test_a():\r\n    pass\r\n\r\ndef test_b():\r\n    pass\r\n')
    _put(repo, 'tools/latin.py', b'# caf\xe9\nx = 1\n')
    _put(repo, 'docs/index.md', b'# x\n')
    facts = metrics.repo_facts()
    assert facts['py_files'] == 2
    assert facts['loc'] == 5 + 2
    assert facts['tests'] == 2


def test_a_large_source_file_is_counted_in_full(repo):
    _put(repo, 'pyproject.toml', b'version = "1.0"\n')
    _put(repo, 'docs/index.md', b'# x\n')
    _put(repo, 'tools/big.py', b'x = 1\n' * 200_000)
    assert metrics.repo_facts()['loc'] == 200_000
