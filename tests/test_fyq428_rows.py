"""fyq428 audit rows: each test fails on the defect its row names.

Nothing here opens a GUI, a browser or a real config dir: state lives under tmp_path,
and the failing writes are monkeypatched."""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TOOLS))

from claude_sessions import jsonstore, workspace  # noqa: E402


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mutcheck_stage = _load('mutcheck_stage')


def test_save_manifest_does_not_fall_through_when_existing_candidate_fails(monkeypatch, tmp_path):
    proj, folder = tmp_path / 'proj', tmp_path / 'folder'
    first = proj / workspace.MANIFEST_DIR / workspace.MANIFEST_NAME
    first.parent.mkdir(parents=True)
    first.write_text('{"stale": true}', encoding='utf-8')
    real_write = workspace._c.write_json_atomic

    def fail_on_first(path, obj, **kw):
        if os.path.abspath(path) == os.path.abspath(first):
            return False
        return real_write(path, obj, **kw)

    monkeypatch.setattr(workspace._c, 'write_json_atomic', fail_on_first)
    assert workspace.save_manifest(str(proj), workspace._empty_manifest(), str(folder)) is False
    assert first.read_text(encoding='utf-8') == '{"stale": true}'


def test_quarantine_failure_marks_the_corrupt_file_unreadable(monkeypatch, tmp_path):
    path = tmp_path / 'state.json'
    path.write_text('{truncated', encoding='utf-8')
    key = os.path.abspath(str(path))

    def locked(src, dst):
        raise PermissionError('locked')

    monkeypatch.setattr(jsonstore.os, 'replace', locked)
    assert jsonstore.load(str(path)) == {}
    assert key in jsonstore.unreadable
    assert path.read_text(encoding='utf-8') == '{truncated'
    jsonstore.unreadable.discard(key)
    jsonstore.last_corruption.pop(key, None)


def test_mutcheck_stage_counts_only_a_failing_test_as_caught(monkeypatch, tmp_path):
    src, bak = tmp_path / 'stage.js', tmp_path / 'stage.js.mutbak'
    src.write_text('const seen = new Set(), V = [];', encoding='utf-8')
    monkeypatch.setattr(mutcheck_stage, 'SRC', str(src))
    monkeypatch.setattr(mutcheck_stage, 'BAK', str(bak))
    monkeypatch.setattr(mutcheck_stage, '_dirty', lambda path: '')
    monkeypatch.setattr(mutcheck_stage, 'MUTS', [
        ('const seen = new Set(), V = [];', 'const seen = new Map(), V = [];',
         'test_no_such_test_id')])

    def missing_id(*a, **k):
        return subprocess.CompletedProcess(a[0], 4)
    monkeypatch.setattr(mutcheck_stage.subprocess, 'run', missing_id)
    assert mutcheck_stage.main() == 1
    assert src.read_text(encoding='utf-8') == 'const seen = new Set(), V = [];'
