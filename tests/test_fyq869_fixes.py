"""fyq869: fixes from the fyq863 leftovers. Each red test fails on the defect before its fix."""

import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
FLOW = ROOT / 'claude_sessions' / 'web' / 'flow.js'


def _load_tool(name):
    spec = importlib.util.spec_from_file_location(name + '_fyq869', TOOLS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# tools/mutate_p11.py _recover: one bad file must not leave the others mutated

def test_recover_restores_every_file_when_one_write_fails(monkeypatch, tmp_path):
    mutate_p11 = _load_tool('mutate_p11')
    monkeypatch.setattr(mutate_p11, 'ROOT', str(tmp_path))
    originals = {'a.py': 'A = 1\n', 'b.py': 'B = 2\n'}
    for rel in originals:
        (tmp_path / rel).write_text('MUTATED\n', encoding='utf-8')
    (tmp_path / mutate_p11.JOURNAL).write_text(json.dumps(originals), encoding='utf-8')
    real = mutate_p11._write

    def locked_for_a(path, text):
        if path.endswith('a.py'):
            raise OSError('locked by a reader')
        return real(path, text)
    monkeypatch.setattr(mutate_p11, '_write', locked_for_a)
    with pytest.raises(SystemExit, match='still mutated'):
        mutate_p11._recover()
    assert (tmp_path / 'b.py').read_text(encoding='utf-8') == 'B = 2\n'
    assert (tmp_path / mutate_p11.JOURNAL).exists()


# tools/p21_classifier_moves.py _write_atomic: no fixed temp name, data synced before the rename

def test_p21_write_atomic_uses_a_unique_temp_and_fsyncs(monkeypatch, tmp_path):
    p21 = _load_tool('p21_classifier_moves')
    out = tmp_path / 'out.json'
    (tmp_path / 'out.json.tmp').mkdir()     # the old fixed temp name: the write failed on it
    synced = []
    real_fsync = os.fsync
    monkeypatch.setattr(os, 'fsync', lambda fd: (synced.append(fd), real_fsync(fd))[1])
    p21._write_atomic(out, '{"a": 1}')
    assert out.read_text(encoding='utf-8') == '{"a": 1}'
    assert synced
    assert sorted(p.name for p in tmp_path.iterdir()) == ['out.json', 'out.json.tmp']


# claude_sessions/web/flow.js: a non-string label and inherited TIER names (node + vm stub,
# the same harness shape as tests/test_fyq776_flow_space.py)

_FLOW_HARNESS = r"""
const vm = require('vm');
function stubEl() {
  const o = {
    style: {}, classList: {add() {}, remove() {}, toggle() {}},
    addEventListener() {}, setPointerCapture() {}, value: '1', checked: false,
    hidden: false, textContent: '', innerHTML: '', width: 800, height: 400,
    getBoundingClientRect: () => ({left: 0, top: 0, right: 800, bottom: 400, width: 800, height: 400}),
  };
  o.getContext = () => new Proxy({}, {
    get: (t, p) => (p in t ? t[p] : (p === 'fillText' ? (s) => sandbox.drawn.push(String(s)) : () => {})),
    set: (t, p, v) => { t[p] = v; return true; },
  });
  return o;
}
const sandbox = {
  console, FLOW: [], COLORS: {}, POLL: '1', drawn: [],
  META: {offset: 0, harness: 'claude', models: [], first: null, capped: false},
  document: {hidden: false, addEventListener() {}, querySelector: () => stubEl()},
  location: {pathname: '/flow', search: '?k=t&enc=e&sid=s'},
  matchMedia: () => ({matches: false}), devicePixelRatio: 1,
  addEventListener() {}, removeEventListener() {},
  requestAnimationFrame: () => 0, cancelAnimationFrame() {},
  setInterval: () => 0, clearInterval() {}, setTimeout: () => 0, clearTimeout() {},
  fetch: () => new Promise(() => {}),
};
vm.createContext(sandbox);
vm.runInContext(FLOW_SRC + ';', sandbox);
console.log(JSON.stringify(vm.runInContext(CASE, sandbox)));
"""


def _flow(case_js):
    if shutil.which('node') is None:
        pytest.skip('node not available')
    src = FLOW.read_text(encoding='utf-8')
    script = ('const FLOW_SRC = ' + json.dumps(src) + ';\nconst CASE = ' + json.dumps(case_js)
              + ';\n' + _FLOW_HARNESS)
    proc = subprocess.run(['node', '-'], input=script, capture_output=True, text=True,
                          timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def test_a_tier_lookup_of_an_inherited_name_is_a_plain_lane_height():
    got = _flow('EVS = [{type: "constructor", t: 0, lane: 0, name: "x"}]; axis(); cur = TOTAL; '
                'Number.isFinite(sy(EVS[0]))')
    assert got is True


def test_a_non_string_tool_label_is_drawn_not_thrown():
    got = _flow('EVS = [{type: "tool", t: 0, lane: 0, name: 12345}]; axis(); cur = TOTAL; '
                'draw(); drawn')
    assert '12345' in got, got


# archeus/cli/gui.py estop: the tray swaps the global sys.stdout for main.estop. Passing a stream
# instead would break the pinned fakes in tests/v1/unit/test_gaps_cli_gui.py and test_gaps9_*.py.

@pytest.mark.xfail(strict=True, reason='OWNER: gui.estop swaps global stdout/stderr (T-9416 #9); '
                   'a stream argument to main.estop breaks pinned fakes, see test_gaps_cli_gui.py')
def test_the_tray_estop_leaves_the_global_stdout_alone(monkeypatch):
    import sys
    from archeus.cli import gui
    from archeus.cli import main as cli_main
    seen = []

    def estop(*args):
        seen.append(sys.stdout)
        return 0
    monkeypatch.setattr(cli_main, 'estop', estop)
    gui.estop()
    assert seen == [sys.stdout]
