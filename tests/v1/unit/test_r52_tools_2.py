"""tools/audit_site.py: the page list read from the built site folder (_paths) and from the apex
sitemap (_www_paths). Both read fixture folders under tmp_path; no browser, no server, no npx."""

import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


@pytest.fixture
def audit(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        'audit_site_under_test', os.path.join(ROOT, 'tools', 'audit_site.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    site = tmp_path / 'site'
    site.mkdir()
    monkeypatch.setattr(mod, 'SITE', str(site))
    monkeypatch.setattr(mod, 'WWW', str(tmp_path / 'www'))
    return mod, site


def _page(site, *parts):
    folder = site.joinpath(*parts)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'index.html').write_text('<html></html>', encoding='utf-8')


def test_the_root_and_nested_pages_are_routes_with_a_trailing_slash(audit):
    mod, site = audit
    _page(site)
    _page(site, 'docs', 'intro')
    assert mod._paths() == ['/', '/docs/intro/']


def test_a_folder_without_an_index_page_is_not_a_route(audit):
    mod, site = audit
    (site / 'assets').mkdir()
    (site / 'assets' / 'app.js').write_text('x', encoding='utf-8')
    assert mod._paths() == []


def test_a_folder_name_with_a_hash_is_routed_percent_encoded(audit):
    mod, site = audit
    _page(site, 'c#')
    assert mod._paths() == ['/c%23/']


@pytest.mark.skipif(os.name == 'nt', reason='a ? cannot be in a Windows folder name')
def test_a_folder_name_with_a_question_mark_is_routed_percent_encoded(audit):
    mod, site = audit
    _page(site, 'q?x')
    assert mod._paths() == ['/q%3Fx/']


def test_the_apex_sitemap_routes_are_its_locations_paths_deduplicated(audit):
    mod, _site = audit
    sm = os.path.join(mod.WWW, '.next', 'server', 'app')
    os.makedirs(sm)
    with open(os.path.join(sm, 'sitemap.xml.body'), 'w', encoding='utf-8') as f:
        f.write('<urlset><url><loc>https://example.invalid/docs/a</loc></url>'
                '<url><loc>https://example.invalid/docs/a</loc></url>'
                '<url><loc>https://example.invalid</loc></url></urlset>')
    assert mod._www_paths() == ['/', '/docs/a']


def test_a_missing_apex_sitemap_gives_no_routes(audit):
    mod, _site = audit
    assert mod._www_paths() == []


def _hooks(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        'mkdocs_hooks_under_test', os.path.join(ROOT, 'tools', 'mkdocs_hooks.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    repo = tmp_path / 'repo'
    (repo / 'docs').mkdir(parents=True)
    (tmp_path / 'outside.md').write_text('SECRET-OUTSIDE', encoding='utf-8')
    monkeypatch.setattr(mod, 'ROOT', str(repo))
    return mod


def test_an_include_of_a_file_inside_the_repo_is_expanded(monkeypatch, tmp_path):
    mod = _hooks(monkeypatch, tmp_path)
    (tmp_path / 'repo' / 'docs' / 'part.md').write_text('inner', encoding='utf-8')
    assert mod._expand('a\n--8<-- "docs/part.md"\nb') == 'a\ninner\nb'


@pytest.mark.xfail(strict=True, reason='mkdocs_hooks.py:52-58 _expand: an include path is joined '
                                       'onto the repo root with no containment check, so a '
                                       'relative or absolute path reads a file outside the repo '
                                       'into the published page; whether includes may leave the '
                                       'repo is the owner\'s call')
def test_an_include_that_climbs_out_of_the_repo_is_not_expanded(monkeypatch, tmp_path):
    mod = _hooks(monkeypatch, tmp_path)
    text = '--8<-- "../outside.md"'
    assert 'SECRET-OUTSIDE' not in mod._expand(text)
