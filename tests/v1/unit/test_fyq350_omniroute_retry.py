import time

from claude_sessions import omniroute


def test_retry_that_the_budget_skips_keeps_the_timeout(monkeypatch):
    def slow_probe(base_url, mid, api_key='', timeout=0):
        time.sleep(1.2)
        return False, '', 'request timed out'

    monkeypatch.setattr(omniroute, 'test_live', slow_probe)
    out = omniroute.probe_models('http://127.0.0.1:1', ['m1'], timeout=1, budget=2)
    assert [r['status'] for r in out] == ['timeout']
