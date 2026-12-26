"""Guards for the resource and concurrency fixes of card fyq336 (triage r54): servers
shut down on every exit path, subprocesses reaped after kill, timeouts caught.
Browsers, npx and sockets are faked; nothing starts a real server or process."""

import importlib.util
import os
import subprocess
import sys
import types
import urllib.error

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


def load_tool(name):
    spec = importlib.util.spec_from_file_location(
        'tool_r54_' + name, os.path.join(ROOT, 'tools', name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeServer:
    def __init__(self):
        self.shut = False
        self.closed = False
        self.server_address = ('127.0.0.1', 8803)

    def serve_forever(self):
        pass

    def shutdown(self):
        self.shut = True

    def server_close(self):
        self.closed = True


class FakeProc:
    def __init__(self, events=None):
        self.events = events if events is not None else []

    def poll(self):
        return None

    def kill(self):
        self.events.append('kill')

    def wait(self, timeout=None):
        self.events.append('wait')
        return 0


class _BrowserDied:
    def __enter__(self):
        raise RuntimeError('browser died')

    def __exit__(self, *exc):
        return False


def _fake_playwright(monkeypatch):
    pkg = types.ModuleType('playwright')
    sync_api = types.ModuleType('playwright.sync_api')
    sync_api.sync_playwright = _BrowserDied
    pkg.sync_api = sync_api
    monkeypatch.setitem(sys.modules, 'playwright', pkg)
    monkeypatch.setitem(sys.modules, 'playwright.sync_api', sync_api)


@pytest.fixture
def audit_site():
    return load_tool('audit_site')


def _site(audit_site, monkeypatch, tmp_path, httpd, www):
    monkeypatch.setattr(audit_site, 'SITE', str(tmp_path))
    monkeypatch.setattr(audit_site, '_serve', lambda d: (httpd, 'http://127.0.0.1:1'))
    monkeypatch.setattr(audit_site, '_paths', lambda: ['/'])
    monkeypatch.setattr(audit_site, '_www_paths', lambda: ['/x'])
    monkeypatch.setattr(audit_site, '_serve_www', www)
    _fake_playwright(monkeypatch)


def test_a_www_start_failure_still_shuts_the_docs_server(audit_site, tmp_path, monkeypatch):
    httpd = FakeServer()
    _site(audit_site, monkeypatch, tmp_path, httpd, lambda: (None, ''))
    assert audit_site.main(['--www']) == 1
    assert httpd.shut and httpd.closed


def test_a_browser_failure_kills_and_reaps_the_www_server(audit_site, tmp_path, monkeypatch):
    httpd = FakeServer()
    events = []
    proc = FakeProc(events)
    _site(audit_site, monkeypatch, tmp_path, httpd,
          lambda: (proc, 'http://127.0.0.1:2'))
    with pytest.raises(RuntimeError, match='browser died'):
        audit_site.main(['--www'])
    assert httpd.shut and httpd.closed
    assert events == ['kill', 'wait']


def test_a_www_server_killed_on_timeout_is_reaped(audit_site, tmp_path, monkeypatch):
    import shutil
    import time
    (tmp_path / '.next').mkdir()
    events = []
    proc = FakeProc(events)
    monkeypatch.setattr(audit_site, 'WWW', str(tmp_path))
    monkeypatch.setattr(shutil, 'which', lambda name: 'npx')
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: proc)
    monkeypatch.setattr(time, 'sleep', lambda s: None)

    def refuse(*a, **k):
        raise urllib.error.URLError('refused')
    import urllib.request
    monkeypatch.setattr(urllib.request, 'urlopen', refuse)
    assert audit_site._serve_www() == (None, '')
    assert events == ['kill', 'wait']


class _FakeTourPage:
    def __init__(self, tour_result):
        self.tour_result = tour_result

    def goto(self, *a, **k):
        pass

    def wait_for_timeout(self, ms):
        pass

    def evaluate(self, js, *a):
        if 'TOUR.start' in js:
            if isinstance(self.tour_result, BaseException):
                raise self.tour_result
            return self.tour_result
        return None


class _FakeTourPlaywright:
    def __init__(self, tour_result):
        self.page = _FakeTourPage(tour_result)
        self.chromium = self

    def launch(self, **k):
        return self

    def new_page(self, **k):
        return self.page

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _capture_site(capture_tour, monkeypatch, tour_result):
    srv = FakeServer()
    monkeypatch.setattr(capture_tour, 'ThreadingHTTPServer', lambda addr, h: srv)
    pkg = types.ModuleType('playwright')
    sync_api = types.ModuleType('playwright.sync_api')
    sync_api.sync_playwright = lambda: _FakeTourPlaywright(tour_result)
    pkg.sync_api = sync_api
    monkeypatch.setitem(sys.modules, 'playwright', pkg)
    monkeypatch.setitem(sys.modules, 'playwright.sync_api', sync_api)
    monkeypatch.setattr(sys, 'argv', ['capture_tour.py', '--out', os.devnull])
    return srv


@pytest.fixture
def capture_tour():
    return load_tool('capture_tour')


def test_a_tour_with_no_steps_still_shuts_the_stub_server(capture_tour, monkeypatch):
    srv = _capture_site(capture_tour, monkeypatch, 0)
    assert capture_tour.main() == 1
    assert srv.shut and srv.closed


def test_a_tour_that_raises_still_shuts_the_stub_server(capture_tour, monkeypatch):
    srv = _capture_site(capture_tour, monkeypatch, RuntimeError('tour broke'))
    with pytest.raises(RuntimeError, match='tour broke'):
        capture_tour.main()
    assert srv.shut and srv.closed


def test_a_probe_that_hangs_stops_the_migration_check_with_a_message(tmp_path, monkeypatch,
                                                                     capsys):
    mod = load_tool('_e2e_migration')
    real = tmp_path / 'real'
    real.mkdir()
    (real / ('claude' + 'ctl.json')).write_text('{}', encoding='utf-8')
    (real / 'projects').mkdir()
    monkeypatch.setattr(mod, 'REAL', str(real))

    def hang(*a, **k):
        raise subprocess.TimeoutExpired(a[0], k.get('timeout'))
    monkeypatch.setattr(subprocess, 'run', hang)
    assert mod.main() == 1
    assert 'did not finish' in capsys.readouterr().out


def test_a_git_call_that_times_out_propagates_so_no_metrics_are_written(monkeypatch):
    mod = load_tool('gen_metrics')

    def hang(*a, **k):
        raise subprocess.TimeoutExpired(a[0], k.get('timeout'))
    monkeypatch.setattr(subprocess, 'run', hang)
    with pytest.raises(subprocess.TimeoutExpired):
        mod._git('rev-parse', 'HEAD')


def test_a_sitemap_failure_on_one_host_does_not_stop_the_other(monkeypatch, capsys):
    mod = load_tool('indexnow')
    monkeypatch.setattr(mod, 'key_is_served', lambda host: True)

    def fake_get(url):
        if url.startswith('https://claudectl.space/'):
            raise urllib.error.URLError('sitemap down')
        return '<urlset><url><loc>https://docs.claudectl.space/a</loc></url></urlset>'
    monkeypatch.setattr(mod, '_get', fake_get)
    assert mod.main([]) == 1
    assert 'docs.claudectl.space: 1 URLs' in capsys.readouterr().out


class _FailingCapturePage:
    def on(self, *a):
        pass

    def goto(self, *a, **k):
        pass

    def wait_for_function(self, *a, **k):
        raise RuntimeError('wait timed out')


class _FailingCaptureBrowser:
    def new_page(self, **k):
        return _FailingCapturePage()

    def close(self):
        pass


class _FailingCaptureChromium:
    def launch(self, **k):
        return _FailingCaptureBrowser()


class _FailingCapturePlaywright:
    chromium = _FailingCaptureChromium()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_a_failed_cluster_capture_still_shuts_the_stub_server(tmp_path, monkeypatch):
    import http.server
    import runpy
    srv = FakeServer()
    monkeypatch.setattr(http.server, 'ThreadingHTTPServer', lambda addr, h: srv)
    smoke_gui = types.ModuleType('smoke_gui')
    smoke_gui.PORT = 1
    smoke_gui.H = object
    gui = types.ModuleType('claude_sessions.gui')
    gui.TOKEN = 't'
    pkg = types.ModuleType('claude_sessions')
    pkg.gui = gui
    pw_pkg = types.ModuleType('playwright')
    pw_api = types.ModuleType('playwright.sync_api')
    pw_api.sync_playwright = _FailingCapturePlaywright
    pw_pkg.sync_api = pw_api
    for name, mod in (('smoke_gui', smoke_gui), ('claude_sessions', pkg),
                      ('claude_sessions.gui', gui), ('playwright', pw_pkg),
                      ('playwright.sync_api', pw_api)):
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.setattr(sys, 'argv', ['inspect_cluster.py', str(tmp_path / 'out.png')])
    path = os.path.join(ROOT, 'tools', 'inspect_cluster.py')
    with pytest.raises(RuntimeError, match='wait timed out'):
        runpy.run_path(path, run_name='inspect_cluster_under_test')
    assert srv.shut and srv.closed
