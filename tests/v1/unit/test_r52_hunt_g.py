"""R52 hunt G: strict xfail probes for defects in the unreviewed tools/ scripts.

Each probe states the correct behaviour and fails for the reason in its xfail
reason. Everything runs in tmp_path; subprocess and network are faked.
"""

import importlib.util
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / 'tools'


def _load(name):
    spec = importlib.util.spec_from_file_location('hunt_g_' + name, TOOLS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SOCIAL = ('<meta property="og:title" content="t"><meta property="og:description" content="d">'
          '<meta property="og:url" content="https://x/"><meta property="og:image" content="https://x/i.png">'
          '<meta name="twitter:card" content="summary"><meta name="twitter:image" content="https://x/i.png">')
LD = '<script type="application/ld+json">{"@type":"TechArticle","name":"n"}</script>'


@pytest.mark.xfail(strict=True, reason='check_site_seo measures the escaped source of the '
                   'description, so each &#39; counts 5 characters and a 120-character snippet '
                   'is reported as 200 characters')
def test_description_length_counts_rendered_text_not_escaped_source(tmp_path):
    mod = _load('check_site_seo')
    desc = 'a' * 100 + "&#39;" * 20          # renders as 120 characters
    page = tmp_path / 'page.html'
    page.write_text('<h1>T</h1><link rel="canonical" href="https://x/">'
                    '<meta name="description" content="%s">%s%s' % (desc, SOCIAL, LD),
                    encoding='utf-8')
    problems = []
    mod._check(str(page), str(tmp_path), ('TechArticle',), problems, images=False)
    assert not [p for p in problems if 'description' in p], problems


@pytest.mark.xfail(strict=True, reason='_mut_migration counts any non-zero pytest exit as a caught '
                   'mutant, so pytest exit 5 (no tests collected) passes the gate')
def test_no_tests_collected_is_not_a_caught_mutant(monkeypatch, tmp_path):
    mod = _load('_mut_migration')
    target = tmp_path / 'migrate.py'
    target.write_text("OLD = 'claudectl'\n", encoding='utf-8')
    monkeypatch.setattr(mod, 'TARGET', str(target))
    monkeypatch.setattr(mod, 'MUTANTS', [('the old name', "OLD = 'claudectl'", "OLD = 'x'")])
    monkeypatch.setattr(mod.subprocess, 'run',
                        lambda *a, **k: types.SimpleNamespace(returncode=5))
    assert mod.main() == 1


@pytest.mark.xfail(strict=True, reason='claude_tool_drift lets a BrokenPipeError from writing to a '
                   'CLI that exits at once escape check(); the uncaught exception exits 1, which '
                   'the contract reads as drift instead of exit 2 (CLI could not be read)')
def test_cli_that_exits_before_reading_stdin_is_error_exit_2(monkeypatch, tmp_path):
    mod = _load('claude_tool_drift')

    class Pipe:
        def write(self, data):
            raise BrokenPipeError(32, 'Broken pipe')

        def close(self):
            pass

    class Proc:
        stdin = Pipe()
        stdout = iter(())

    monkeypatch.setattr(mod.subprocess, 'Popen', lambda *a, **k: Proc())
    monkeypatch.setattr(mod.subprocess, 'run',
                        lambda *a, **k: types.SimpleNamespace(stdout='2.1.0 (Claude Code)\n'))
    monkeypatch.setattr(mod.proc, 'kill_tree', lambda p: None)
    out = mod.check(exe='claude', home=str(tmp_path))
    assert out.get('error'), out


@pytest.mark.xfail(strict=True, reason='claude_tool_drift runs check() on the account config dir '
                   'when no --home is given (config.resolve_config_dir(None)), so the CLI reads '
                   'the account home without being asked')
def test_default_run_does_not_touch_the_account_home(monkeypatch, tmp_path):
    mod = _load('claude_tool_drift')
    called = []
    monkeypatch.setattr(mod.config, 'resolve_config_dir',
                        lambda *a, **k: called.append(a) or str(tmp_path))
    monkeypatch.setattr(mod, '_init', lambda *a, **k: None)
    monkeypatch.setattr(mod.subprocess, 'run',
                        lambda *a, **k: types.SimpleNamespace(stdout='2.1.0 (Claude Code)\n'))
    mod.check(exe='claude')
    assert not called, 'default check resolved an account config dir: %r' % called


@pytest.mark.xfail(strict=True, reason='make_og_card.draw_card swallows a failed mark and still '
                   'overwrites the committed card PNGs without the logo, exit 0')
def test_card_without_mark_does_not_overwrite_committed_png(monkeypatch, tmp_path):
    pytest.importorskip('PIL')
    mod = _load('make_og_card')
    out = tmp_path / 'og-card.png'
    out.write_bytes(b'committed')
    monkeypatch.setattr(mod, 'OUTS', [str(out)])
    monkeypatch.setattr(mod, 'MARK_SRC', str(tmp_path / 'missing.png'))
    try:
        mod.draw_card()
    except Exception:
        pass
    assert out.read_bytes() == b'committed'


@pytest.mark.xfail(strict=True, reason='make_gifs writes graph.gif into docs/, which the module '
                   'docstring says must not happen (docs/ ships on every deploy)')
def test_default_output_is_outside_docs(tmp_path):
    mod = _load('make_gifs')
    assert Path(mod.OUT_DIR).resolve() != (ROOT / 'docs').resolve(), mod.OUT_DIR


@pytest.mark.xfail(strict=True, reason='mkdocs_hooks._sections splits a "## " line inside a fenced '
                   'block as a heading, so a shell comment becomes a FAQ question')
def test_fenced_hash_line_is_not_a_heading():
    mod = _load('mkdocs_hooks')
    names = [name for name, _ in mod._sections('## A\n\n```\n## shell comment\necho ok\n```\n')]
    assert 'shell comment' not in names
