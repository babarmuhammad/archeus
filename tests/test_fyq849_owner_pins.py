"""fyq849 OWNER pins: review findings whose fix needs an owner ruling. Each strict xfail
states the behaviour the review asks for; the owner decides the policy before the code moves."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
sys.path.insert(0, str(ROOT))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9333 #4): an unreadable include exports '
                   'the marker line instead of failing the build; owner picks warn or BuildError')
def test_an_unreadable_include_is_not_exported_as_a_bare_marker(monkeypatch, tmp_path):
    mh = _load('mkhooks_fyq849_a', TOOLS / 'mkdocs_hooks.py')
    (tmp_path / 'docs').mkdir()
    (tmp_path / 'docs' / 'dir.md').mkdir()
    monkeypatch.setattr(mh, 'ROOT', str(tmp_path))
    text = mh._expand('a\n--8<-- "docs/dir.md"\nb')
    assert '--8<--' not in text


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9333 #5): a hand-written jsonld: block is '
                   'overwritten by a derived block; owner picks precedence or a build error')
def test_a_literal_jsonld_block_survives_a_derived_one(tmp_path):
    mh = _load('mkhooks_fyq849_b', TOOLS / 'mkdocs_hooks.py')

    class Page:
        title, canonical_url = 'T', 'https://h/p'
        meta = {'faq_from_headings': True, 'jsonld': '{"@type": "Literal"}'}

    mh.on_page_markdown('## Q\n\nanswer\n', Page(), None)
    assert 'Literal' in Page.meta['jsonld']


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9333 #7): a "## " line inside a fence is '
                   'split as a heading; the pinned skip calls it latent, the owner rules')
def test_a_fenced_hash_line_is_not_a_faq_heading(tmp_path):
    mh = _load('mkhooks_fyq849_c', TOOLS / 'mkdocs_hooks.py')
    names = [name for name, _ in mh._sections('## A\n\n```\n## shell comment\necho ok\n```\n')]
    assert 'shell comment' not in names


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9338 #3): Children.kill_own drops a '
                   'process whose identity cannot be read now; needs a gone-vs-unreadable sentinel')
def test_kill_own_keeps_a_child_whose_identity_it_cannot_read(monkeypatch):
    from tools.pv20_mxc.native import common
    kids = common.Children()
    kids._own = [(4242, 123)]
    monkeypatch.setattr(common, '_process_creation_time', lambda pid: None)
    kids.kill_own()
    assert kids._own == [(4242, 123)]


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9338 #7): a second Evidence on the same root raises FileExistsError (journal.jsonl first, summary.json after); the owner rules the rerun policy '
                   'and overwrite rule')
def test_a_second_run_persists_its_own_summary(tmp_path):
    from tools.pv20_mxc import controller
    root = tmp_path / 'root'
    (root / 'evidence').mkdir(parents=True)
    first, second = (dict.fromkeys(controller.SUMMARY_FIELDS, None) for _ in range(2))
    first['stage'], second['stage'] = 'first', 'second'
    controller.Evidence(root, first).finish()
    controller.Evidence(root, second).finish()
    saved = json.loads((root / 'evidence' / 'summary.json').read_text(encoding='utf-8'))
    assert saved['stage'] == 'second'
