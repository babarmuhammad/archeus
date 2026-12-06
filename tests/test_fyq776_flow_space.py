import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLOW = os.path.join(ROOT, 'claude_sessions', 'web', 'flow.js')

pytestmark = pytest.mark.skipif(shutil.which('node') is None, reason='node not available')

_HARNESS = r"""
const vm = require('vm');
const sandbox = {
  console, FLOW: [], COLORS: {}, POLL: '1',
  META: {offset: 0, harness: 'claude', models: [], first: null, capped: false},
  document: {hidden: false, addEventListener() {}, querySelector: () => stubEl()},
  location: {pathname: '/flow', search: '?k=t&enc=e&sid=s'},
  matchMedia: () => ({matches: false}), devicePixelRatio: 1,
  addEventListener(t, fn) { if (t === 'keydown') sandbox.KEY = fn; },
  removeEventListener() {},
  requestAnimationFrame: () => 0, cancelAnimationFrame() {},
  setInterval: () => 0, clearInterval() {}, setTimeout: () => 0, clearTimeout() {},
  fetch: () => new Promise(() => {}),
};
function stubEl() {
  const o = {
    style: {}, classList: {add() {}, remove() {}, toggle() {}},
    addEventListener() {}, setPointerCapture() {}, value: '1', checked: false,
    hidden: false, textContent: '', innerHTML: '', width: 800, height: 400,
    getBoundingClientRect: () => ({left: 0, top: 0, right: 800, bottom: 400, width: 800, height: 400}),
  };
  o.getContext = () => new Proxy({}, {
    get: (t, p) => (p in t ? t[p] : () => {}),
    set: (t, p, v) => { t[p] = v; return true; },
  });
  return o;
}
vm.createContext(sandbox);
vm.runInContext(FLOW_SRC + ';', sandbox);
function press(target) {
  let prevented = false;
  sandbox.KEY({key: ' ', target, preventDefault() { prevented = true; }});
  return {prevented, playing: vm.runInContext('!!playing', sandbox)};
}
console.log(JSON.stringify({
  checkbox: press({tagName: 'INPUT', type: 'checkbox'}),
  select: press({tagName: 'SELECT'}),
  canvas: press({tagName: 'CANVAS'}),
}));
"""


def _run():
    src = open(FLOW, encoding='utf-8').read()
    script = 'const FLOW_SRC = ' + json.dumps(src) + ';\n' + _HARNESS
    proc = subprocess.run(['node', '-'], input=script, capture_output=True, text=True,
                          timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def test_space_on_a_checkbox_or_select_is_left_to_the_control():
    got = _run()
    assert got['checkbox'] == {'prevented': False, 'playing': False}, got
    assert got['select'] == {'prevented': False, 'playing': False}, got


def test_space_on_the_canvas_still_toggles_playback():
    assert _run()['canvas'] == {'prevented': True, 'playing': True}
