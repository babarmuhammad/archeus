import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


def _load():
    spec = importlib.util.spec_from_file_location(
        'tool_fyq350_indexnow', os.path.join(ROOT, 'tools', 'indexnow.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_sitemap_loc_over_http_on_the_same_host_is_dropped(monkeypatch):
    mod = _load()
    host = 'claudectl.space'
    xml = '<urlset><loc>http://%s/a</loc><loc>https://%s/b</loc></urlset>' % (host, host)
    monkeypatch.setattr(mod, '_get', lambda url: xml)
    assert mod.urls_for(host) == ['https://%s/b' % host]
