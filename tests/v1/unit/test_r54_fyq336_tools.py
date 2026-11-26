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
