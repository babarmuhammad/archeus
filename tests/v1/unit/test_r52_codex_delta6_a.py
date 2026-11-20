"""Probe for the r52 int29 delta6 finding on tools/gen_metrics.py main().

The dashboard file is opened for writing before render() runs, so a render
error leaves docs/dashboard.md truncated. A failed render must leave the
committed page as it was and still raise.
"""

import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

FACTS = {'version': '9.9.9', 'py_files': 1, 'loc': 2, 'tests': 3,
         'docs_pages': 4, 'commits': 5, 'commits_30d': 6}
PREVIOUS = 'last week real numbers\n'


@pytest.fixture
def metrics(monkeypatch):
    spec = importlib.util.spec_from_file_location(
        'gen_metrics_r52_delta6', os.path.join(ROOT, 'tools', 'gen_metrics.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.xfail(strict=True, reason="gen_metrics.main opens OUT with 'w' before render() "
                   "runs, so a render ValueError truncates docs/dashboard.md")
def test_failed_render_keeps_committed_dashboard(metrics, monkeypatch, tmp_path):
    out = tmp_path / 'dashboard.md'
    out.write_text(PREVIOUS, encoding='utf-8')
    monkeypatch.setattr(metrics, 'OUT', str(out))
    monkeypatch.setattr(metrics, 'repo_facts', lambda: dict(FACTS))
    monkeypatch.setattr(metrics, 'remote_facts', lambda: {'dl_day': 'unknown'})
    monkeypatch.setattr(metrics, 'write_badge', lambda tests: None)

    with pytest.raises(ValueError):
        metrics.main([])
    assert out.read_text(encoding='utf-8') == PREVIOUS
