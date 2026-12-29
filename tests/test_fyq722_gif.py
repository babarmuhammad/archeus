"""fyq722 (T-9406 F5): the graph GIF capture must fail when the graph canvas is
missing, not screenshot the whole page and report success."""
import importlib.util
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Page:
    def goto(self, url, **kw):
        pass

    def wait_for_selector(self, sel, **kw):
        pass

    def click(self, sel, **kw):
        raise RuntimeError('no #expand')

    def wait_for_timeout(self, ms):
        pass

    def query_selector(self, sel):
        return None

    def screenshot(self):
        raise AssertionError('captured the page without a canvas')


class _Browser:
    def new_page(self, **kw):
        return _Page()

    def close(self):
        pass


def _fake_playwright(monkeypatch):
    class _P:
        chromium = types.SimpleNamespace(launch=lambda: _Browser())

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    pw = types.ModuleType('playwright')
    sync = types.ModuleType('playwright.sync_api')
    sync.sync_playwright = lambda: _P()
    pw.sync_api = sync
    monkeypatch.setitem(sys.modules, 'playwright', pw)
    monkeypatch.setitem(sys.modules, 'playwright.sync_api', sync)


def test_a_graph_with_no_canvas_fails_instead_of_capturing_the_page(monkeypatch, tmp_path):
    _fake_playwright(monkeypatch)
    html = tmp_path / 'graph.html'
    html.write_text('<html></html>', encoding='utf-8')
    out = tmp_path / 'out.webp'
    spec = importlib.util.spec_from_file_location('capture_graph_gif', os.path.join(ROOT, 'tools', 'capture_graph_gif.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(sys, 'argv', ['capture_graph_gif.py', '--html', str(html), '--out', str(out), '--frames', '2'])
    with pytest.raises(SystemExit) as e:
        mod.main()
    assert e.value.code == 1
    assert not out.exists()
