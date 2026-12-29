"""fyq587 T-3130: sync_rules publishes a rule through config.write_atomic, so a failed
or interrupted publish never truncates the rule file that Claude Code reads."""

import os

from harness import Sandbox

from claude_sessions import config, memrules


def _mem(summary):
    return {
        'entities': [
            {'name': 'Engine', 'type': 'component', 'summary': 'core engine',
             'repo': 'svc', 'module': 'engine', 'source_files': ['svc/engine/core.py']},
            {'name': 'Cache', 'type': 'component', 'summary': 'lru cache',
             'repo': 'svc', 'module': 'engine', 'source_files': ['svc/engine/cache.py']},
        ],
        'relations': [{'source': 'Engine', 'target': 'Cache', 'rel': 'uses', 'unit': 'svc/engine'}],
        'summaries': {'svc/engine': summary},
    }


def test_a_failed_publish_keeps_the_old_rule_bytes(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    assert memrules.sync_rules(actual, folder, _mem('first')) == [memrules.rule_filename('svc', 'engine')]
    p = os.path.join(actual, '.claude', 'rules', memrules.rule_filename('svc', 'engine'))
    before = open(p, 'rb').read()
    monkeypatch.setattr(config, 'write_atomic', lambda path, text, **kw: False)
    assert memrules.sync_rules(actual, folder, _mem('second')) == []
    assert open(p, 'rb').read() == before


def test_a_changed_rule_is_published_through_the_atomic_writer(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    calls = []
    real = config.write_atomic

    def record(path, text, **kw):
        calls.append(path)
        return real(path, text, **kw)
    monkeypatch.setattr(config, 'write_atomic', record)
    memrules.sync_rules(actual, folder, _mem('first'))
    memrules.sync_rules(actual, folder, _mem('first'))
    assert len(calls) == 1
    assert calls[0].endswith(memrules.rule_filename('svc', 'engine'))
