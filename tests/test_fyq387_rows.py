import http.server
import os
import runpy
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Server:
    def __init__(self):
        self.shut = False
        self.closed = False

    def serve_forever(self):
        pass

    def shutdown(self):
        self.shut = True

    def server_close(self):
        self.closed = True


class _BrokenPage:
    def on(self, *a):
        pass

    def goto(self, *a, **k):
        raise RuntimeError('goto failed')


class _TrackedBrowser:
    def __init__(self):
        self.closed = False

    def new_page(self, **k):
        return _BrokenPage()

    def close(self):
        self.closed = True


class _TrackedPlaywright:
    def __init__(self):
        self.browser = _TrackedBrowser()
        self.chromium = types.SimpleNamespace(launch=lambda **k: self.browser)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_2297_f10_inspect_cluster_closes_browser_when_capture_fails(tmp_path, monkeypatch):
    srv = _Server()
    monkeypatch.setattr(http.server, 'ThreadingHTTPServer', lambda addr, h: srv)
    smoke_gui = types.ModuleType('smoke_gui')
    smoke_gui.PORT = 1
    smoke_gui.H = object
    gui = types.ModuleType('claude_sessions.gui')
    gui.TOKEN = 't'
    pkg = types.ModuleType('claude_sessions')
    pkg.gui = gui
    pw = _TrackedPlaywright()
    pw_pkg = types.ModuleType('playwright')
    pw_api = types.ModuleType('playwright.sync_api')
    pw_api.sync_playwright = lambda: pw
    pw_pkg.sync_api = pw_api
    for name, mod in (('smoke_gui', smoke_gui), ('claude_sessions', pkg),
                      ('claude_sessions.gui', gui), ('playwright', pw_pkg),
                      ('playwright.sync_api', pw_api)):
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.setattr(sys, 'argv', ['inspect_cluster.py', str(tmp_path / 'out.png')])
    path = os.path.join(ROOT, 'tools', 'inspect_cluster.py')
    with pytest.raises(RuntimeError, match='goto failed'):
        runpy.run_path(path, run_name='inspect_cluster_under_test')
    assert pw.browser.closed
    assert srv.shut and srv.closed


def test_2298_f11_subdir_removed_before_scandir_is_skipped(tmp_path, monkeypatch):
    from archeus.node import isolation
    root = tmp_path / 'r'
    gone = root / 'gone'
    gone.mkdir(parents=True)
    (root / 'a.bin').write_bytes(b'x' * 5)
    real_scandir = os.scandir

    def vanishing(p):
        if os.fspath(p) == str(gone):
            raise FileNotFoundError(p)
        return real_scandir(p)

    monkeypatch.setattr(isolation.os, 'scandir', vanishing)
    assert isolation._tree_bytes([str(root)]) == 5
    with pytest.raises(FileNotFoundError):
        isolation._tree_bytes([str(gone)])


def test_2311_f7_clone_head_reads_a_packed_ref_past_a_bom(tmp_path):
    from claude_sessions import versions
    git = tmp_path / '.git'
    git.mkdir()
    (git / 'HEAD').write_text('ref: refs/heads/main\n', encoding='utf-8')
    (git / 'packed-refs').write_bytes(b'\xef\xbb\xbf' + ('f' * 40 + ' refs/heads/main\n').encode())
    assert versions._clone_head(str(tmp_path)) == 'f' * 12


def _mutation(script, mid):
    import importlib.util
    spec = importlib.util.spec_from_file_location('mut_' + script, os.path.join(ROOT, 'tools', script))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return next(m for m in mod.MUTATIONS if m[0] == mid)


@pytest.mark.parametrize('script, mid, target', [
    ('mutate_p19_5.py', 'N303', 'clients/app/src/state/orbit.ts'),
    ('mutate_r52_f.py', 'F19d', 'claude_sessions/versions.py'),
    ('mutate_r52_f.py', 'F19e', 'claude_sessions/versions.py'),
    ('mutate_p20.py', 'Q289', 'archeus/node/broker.py'),
])
def test_new_mutants_anchor_once_and_name_an_existing_pin(script, mid, target):
    _id, _desc, edits, tests = _mutation(script, mid)
    src = open(os.path.join(ROOT, target), encoding='utf-8').read()
    for path, old, _new in edits:
        assert path == target
        assert src.count(old) == 1
    for t in tests:
        if t.startswith('node:test/'):
            file = os.path.join(ROOT, 'clients', 'app', 'test', t[len('node:test/'):])
        else:
            file = os.path.join(ROOT, t.split('::')[0])
        assert os.path.exists(file), t


def test_9080_f8_event_payload_rejects_a_lone_surrogate():
    from archeus.core.domain import ids
    from archeus.core.domain.events import new_event
    from archeus.core.domain.values import Ref
    actor = Ref('user_device', ids.new_id('principal'))
    with pytest.raises(ValueError, match='payload is not JSON-serialisable'):
        new_event('mission.updated', Ref('mission', ids.new_id('mission')), actor,
                  payload={'text': 'a\udc80b'}, workspace=ids.GLOBAL_WORKSPACE)


def test_9085_f7_fake_harness_reports_the_python_that_is_not_pythonw(tmp_path, monkeypatch):
    from archeus.harnesses import fake
    pythonw = tmp_path / 'pythonw.exe'
    pythonw.write_bytes(b'')
    (tmp_path / 'python.exe').write_bytes(b'')
    monkeypatch.setattr(sys, 'executable', str(pythonw))
    info = fake.FakeHarness().discover()
    assert os.path.basename(info.executable).lower() == 'python.exe'


def test_9085_f6_inspection_matches_manifest_and_agent_names_in_any_case(tmp_path):
    from archeus.core.world import inspection
    (tmp_path / 'PyProject.toml').write_text(
        '[project]\ndependencies = ["flask>=2"]\n', encoding='utf-8')
    (tmp_path / 'claude.md').write_text('# notes\n', encoding='utf-8')
    obs, _payload = inspection.inspect(str(tmp_path))
    assert 'flask' in [d['name'] for d in obs['dependencies']]
    assert obs['agent_config'] == ['claude.md']
