import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    spec = importlib.util.spec_from_file_location(
        'tool_fyq847_gen_metrics', os.path.join(ROOT, 'tools', 'gen_metrics.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_failed_git_counts_publish_a_dash_not_zero(monkeypatch):
    mod = _load()
    monkeypatch.setenv('GEN_METRICS_TESTS', 'defs')
    monkeypatch.setattr(mod, '_git', lambda *a: '')
    facts = mod.repo_facts()
    assert facts['commits'] is None
    assert facts['commits_30d'] is None
    assert mod._n(facts['commits']) == '—'


def test_git_counts_are_numbers_when_git_answers(monkeypatch):
    mod = _load()
    monkeypatch.setenv('GEN_METRICS_TESTS', 'defs')
    monkeypatch.setattr(mod, '_git', lambda *a: '1234' if 'rev-list' in a else '')
    facts = mod.repo_facts()
    assert facts['commits'] == 1234
    assert facts['commits_30d'] == 1234
