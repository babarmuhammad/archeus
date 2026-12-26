"""fyq1039 (T-2550 F10, F12): search stops at its limit, the Origin check binds the
Host it compares, and the output window past EOF is pinned as an OWNER item.
"""
from types import SimpleNamespace

import pytest

from archeus.api import auth
from archeus.core.application import queries
from archeus.core.execution import output


def test_search_stops_scanning_once_the_limit_is_met(monkeypatch):
    pulled = []

    def listed(conn, cls):
        for i in range(1000):
            pulled.append(i)
            text = 'alpha %d' % i
            yield SimpleNamespace(entity=SimpleNamespace(title=text, name=text))

    monkeypatch.setattr(queries.rows, 'listed', listed)
    monkeypatch.setattr(queries, 'view', lambda r: {'id': r.entity.title, 'title': r.entity.title,
                                                    'name': r.entity.title, 'state': 's', 'version': 1})
    monkeypatch.setattr(queries, 'system_value', lambda d, h: d)
    out = queries.search(None, 'alpha', homes=lambda: None)
    assert len(out['missions']) == queries.SEARCH_LIMIT
    assert len(pulled) <= 3 * queries.SEARCH_LIMIT


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='OWNER: fetch_ok alone accepts a forged Host; host_ok is the gate '
                          '(pinned by test_gaps27_api_auth_origin_a); refuse here too if the owner agrees')
def test_origin_fetch_check_refuses_a_host_it_does_not_serve():
    o = auth.Origin(47123)
    assert o.fetch_ok({'Host': 'evil.example', 'Origin': 'https://evil.example'}) is False


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='OWNER: an offset past EOF reads as caught up; the answer shape '
                          'must say so (truncated or a reset flag) before the route changes')
def test_output_window_past_eof_is_not_reported_as_caught_up(tmp_path):
    path = tmp_path / 'stream.jsonl'
    path.write_bytes(b'{"type": "a"}\n')
    _, cut = output._window(str(path), 10_000)
    assert cut is True
