"""fyq587 T-3135: a lesson scan books only the cost of a Claude call it made, never a
figure an earlier call on the same thread left unclaimed."""

import copy

from claude_sessions import conventions, lessons, memory


def test_a_scan_that_makes_no_call_books_no_cost(monkeypatch, tmp_path):
    mem = {'entities': [], 'relations': [], 'cost_usd_total': 0.0, 'cost_history': []}
    saved = []
    monkeypatch.setattr(memory, 'load_memory', lambda p, f: copy.deepcopy(mem))
    monkeypatch.setattr(memory, 'save_memory', lambda p, f, m: saved.append(copy.deepcopy(m)))
    monkeypatch.setattr(memory, '_report_progress', lambda *a, **k: None)
    monkeypatch.setattr(lessons, 'extract_lessons', lambda *a: [])
    monkeypatch.setattr(lessons, 'apply_decay', lambda m: None)
    monkeypatch.setattr(conventions, 'sync_to_global', lambda: None)
    memory._tls.last_call_cost = 99.0
    try:
        lessons.scan_sessions(str(tmp_path), 'proj', sids=['s1'])
    finally:
        memory._tls.last_call_cost = None
    assert saved[-1]['cost_usd_total'] == 0.0
