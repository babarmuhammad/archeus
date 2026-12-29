"""fyq751: tools/mkdocs_hooks.py on_post_build must not replace the published
llms-full.txt with a partial aggregate (a dirty build only saw the changed pages),
and must not truncate the previous file before the new bytes are written.
"""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('mkhooks_fyq751', ROOT / 'tools' / 'mkdocs_hooks.py')
mh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mh)


def _page(title, url):
    return SimpleNamespace(title=title, canonical_url=url, meta={})


def _config(site_dir):
    return {'site_name': 'Site', 'site_description': 'Desc', 'site_url': 'https://x.test/',
            'site_dir': str(site_dir)}


@pytest.fixture(autouse=True)
def _clean_pages():
    mh._PAGES.clear()
    yield
    mh._PAGES.clear()


def _complete_build(config):
    mh.on_pre_build(config)
    mh.on_page_markdown('# A\n\nbody of alpha\n', _page('Alpha', 'https://x.test/a/'), config)
    mh.on_page_markdown('# B\n\nbody of beta\n', _page('Beta', 'https://x.test/b/'), config)
    mh.on_post_build(config)


def test_a_dirty_build_does_not_shrink_the_published_manual(tmp_path):
    config = _config(tmp_path)
    _complete_build(config)
    out = tmp_path / 'llms-full.txt'
    complete = out.read_text(encoding='utf-8')
    assert 'body of alpha' in complete and 'body of beta' in complete

    mh.on_pre_build(config, dirty=True)
    mh.on_page_markdown('# B\n\nbody of beta v2\n', _page('Beta', 'https://x.test/b/'), config)
    mh.on_post_build(config, dirty=True)

    text = out.read_text(encoding='utf-8')
    assert 'body of alpha' in text, 'a dirty build (one changed page) replaced the complete manual'
    assert 'body of beta' in text


def test_a_dirty_build_with_no_previous_file_still_writes_it(tmp_path, capsys):
    config = _config(tmp_path)
    mh.on_pre_build(config, dirty=True)
    mh.on_page_markdown('# B\n\nbody of beta\n', _page('Beta', 'https://x.test/b/'), config)
    mh.on_post_build(config, dirty=True)
    assert 'body of beta' in (tmp_path / 'llms-full.txt').read_text(encoding='utf-8')


def test_an_interrupted_write_leaves_the_previous_manual_intact(tmp_path, monkeypatch):
    config = _config(tmp_path)
    _complete_build(config)
    out = tmp_path / 'llms-full.txt'
    before = out.read_bytes()

    real_open = open

    class _Failing:
        def __init__(self, f):
            self._f, self._n = f, 0

        def write(self, s):
            self._f.write(s[:len(s) // 2])
            raise OSError(28, 'No space left on device')

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self._f.close()
            return False

    def boom(path, *a, **kw):
        f = real_open(path, *a, **kw)
        if str(path).startswith(str(out)) and 'w' in (a[0] if a else kw.get('mode', 'r')):
            return _Failing(f)
        return f

    monkeypatch.setattr(mh, 'open', boom, raising=False)
    mh._PAGES.extend([('Alpha', 'https://x.test/a/', 'body of alpha'),
                      ('Beta', 'https://x.test/b/', 'body of beta')])
    with pytest.raises(OSError):
        mh.on_post_build(config)
    assert out.read_bytes() == before
    assert not list(tmp_path.glob('*.tmp'))


def test_a_normal_build_bytes_are_unchanged(tmp_path):
    config = _config(tmp_path)
    _complete_build(config)
    text = (tmp_path / 'llms-full.txt').read_text(encoding='utf-8')
    assert text.startswith('# Site\n\n> Desc\n\nThe complete archeus documentation as one file. '
                           'The linked index is at https://x.test/llms.txt.\n')
    assert text.index('# Alpha') < text.index('# Beta')
    assert 'Source: https://x.test/a/' in text
