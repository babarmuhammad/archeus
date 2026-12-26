"""fyq502 audit rows (G128-G136): each test fails on the defect its row names. Tools are loaded
from their files; nothing reaches a socket, a real config dir, a browser or a real account home."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TOOLS))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gen_ui = _load('gen_ui')


def _tokens():
    return json.loads((ROOT / 'clients' / 'app' / 'tokens' / 'tokens.json').read_text(encoding='utf-8'))


# G128 tools/gen_ui.py: a non-integer motion value is reported, not written as a truncated ms
def test_gen_ui_reports_a_fractional_motion_value():
    t = _tokens()
    t['motion']['fast'] = 1.5
    assert any('motion' in line and 'fast' in line for line in gen_ui.tokens_problems(t))


def test_gen_ui_reports_a_string_motion_value():
    t = _tokens()
    t['motion']['fast'] = 'x'
    assert any('fast' in line for line in gen_ui.tokens_problems(t))


# G132 tools/capture_tour.py: the stub server takes an ephemeral port, not the fixed 8803
def test_capture_tour_starts_when_port_8803_is_taken(monkeypatch, tmp_path):
    import socket
    import types

    ct = _load("capture_tour")

    class Stop(Exception):
        pass

    def sync_playwright():
        raise Stop()

    fake = types.ModuleType('playwright.sync_api')
    fake.sync_playwright = sync_playwright
    monkeypatch.setitem(sys.modules, 'playwright', types.ModuleType('playwright'))
    monkeypatch.setitem(sys.modules, 'playwright.sync_api', fake)
    monkeypatch.setattr(sys, 'argv', ['capture_tour.py', '--out', str(tmp_path / 't.webp')])
    busy = socket.socket()
    try:
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            busy.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        busy.bind(('127.0.0.1', 8803))
        busy.listen(1)
        with pytest.raises(Stop):
            ct.main()
    finally:
        busy.close()


# G133 tools/capture_graph_gif.py: the file URL is built by a real path-to-URI conversion
def test_capture_graph_gif_url_survives_hash_and_space(monkeypatch, tmp_path):
    import types
    from pathlib import Path

    cg = _load('capture_graph_gif')
    html = tmp_path / 'my graph #1.html'
    html.write_text('<canvas></canvas>', encoding='utf-8')
    seen = []

    class Stop(Exception):
        pass

    class Page:
        def __init__(self, **_kw):
            pass

        def goto(self, url):
            seen.append(url)
            raise Stop()

    class Browser:
        def new_page(self, **kw):
            return Page(**kw)

    class Chromium:
        def launch(self):
            return Browser()

    class Pw:
        chromium = Chromium()

    class Ctx:
        def __enter__(self):
            return Pw()

        def __exit__(self, *exc):
            return False

    fake = types.ModuleType('playwright.sync_api')
    fake.sync_playwright = lambda: Ctx()
    monkeypatch.setitem(sys.modules, 'playwright', types.ModuleType('playwright'))
    monkeypatch.setitem(sys.modules, 'playwright.sync_api', fake)
    monkeypatch.setattr(sys, 'argv', ['capture_graph_gif.py', '--html', str(html),
                                      '--out', str(tmp_path / 'g.webp')])
    with pytest.raises(Stop):
        cg.main()
    assert seen == [Path(str(html)).as_uri()]


# G134 tools/fuzz_p20.py: a failure line that cannot be encoded does not stop the summary
def test_fuzz_p20_summary_survives_a_cp1252_console(monkeypatch, tmp_path):
    import io

    fz = _load('fuzz_p20')
    import archeus.core.runtime as runtime

    class Core:
        def __init__(self, **_kw):
            self.api = None
            self.local = {'token': 't'}

        def start(self):
            return self

        def stop(self, drain=False):
            pass

    monkeypatch.setattr(runtime, 'Core', Core)
    monkeypatch.setattr(fz, 'fuzz_routes', lambda *a: [])
    monkeypatch.setattr(fz, 'fuzz_canonical', lambda *a: ['route \U0001F600 unsafe'])
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    buf = io.BytesIO()
    monkeypatch.setattr(sys, 'stdout', io.TextIOWrapper(buf, encoding='cp1252'))
    code = fz.main([])
    sys.stdout.flush()
    text = buf.getvalue().decode('cp1252', errors='replace')
    assert code == 1 and '1 failures' in text


# G135 tools/smoke_gui.py: the live-account check reads the page, not a local recompute
def test_smoke_gui_live_accounts_are_read_from_the_page():
    src = (TOOLS / 'smoke_gui.py').read_text(encoding='utf-8')
    block = src[src.index('# Activity reads LIVE SESSIONS'):src.index('# ── the guided tour ──')]
    assert 'const live=d.live' not in block
    assert 'feedDashboard(' in block and "querySelector('#iJobsFoot')" in block


# G136 tools/make_og_card.py: a card without the mark is never saved
def test_make_og_card_refuses_to_save_without_the_mark(monkeypatch, tmp_path):
    om = _load('make_og_card')
    out = tmp_path / 'og.png'
    monkeypatch.setattr(om, 'OUTS', [str(out)])
    monkeypatch.setattr(om, 'BULLETS', ['x' * 300])
    with pytest.raises(SystemExit):
        om.draw_card()
    assert not out.exists()
