"""R52 probes for archeus/core/context (assemble.py, levels.py), archeus/core/knowledge
(ingest.py) and archeus/core/routing (router.py).

Estimate (written before the work): low 2 h, likely 3 h, high 5 h.

Each probe is an input the source takes from outside: a file name and its body, a
Unicode query, a secret shaped from fragments, an adapter's effort names, a NaN or inf
figure. The two strict xfails name the defect and its file:line.
"""

import math
import os
from types import SimpleNamespace

import pytest

from archeus.core.context import assemble as A
from archeus.core.context import levels as P
from archeus.core.domain import entities
from archeus.core.homes import Homes
from archeus.core.knowledge import ingest
from archeus.core.routing import router as R
from claude_sessions.lexical import tokens_estimate
from archeus.infra.db import rows


class FakeArtifacts:
    def put(self, data):
        return 'sha-' + str(len(data))


@pytest.fixture
def artifacts(monkeypatch):
    monkeypatch.setattr(ingest, 'artifacts', FakeArtifacts())


def _file(tmp_path, name, data):
    p = tmp_path / name
    p.write_bytes(data)
    return os.fspath(p)


@pytest.mark.xfail(strict=True, reason='ingest.py:42-47 the first date match is checked alone: a file '
                   'name with an impossible date refuses the file even when its first lines hold a valid '
                   'date')
def test_an_impossible_name_date_does_not_hide_a_valid_date_in_the_body(tmp_path, artifacts):
    p = _file(tmp_path, 'sync-2026-13-45.md', b'# Sync\nkickoff on 2026-05-04\n')
    assert ingest.read_notes(p)['held_at'] == '2026-05-04'


def test_a_unicode_file_name_with_spaces_gives_its_date_and_name(tmp_path, artifacts):
    p = _file(tmp_path, 'Réunion équipe 2026-05-04.md', 'corps\n'.encode('utf-8'))
    got = ingest.read_notes(p)
    assert got['held_at'] == '2026-05-04'
    assert got['name'] == 'Réunion équipe'


def test_non_utf8_body_is_read_with_replacement_not_refused(tmp_path, artifacts):
    p = _file(tmp_path, 'notes.md', b'# Sync\n\xff\xfe kickoff 2026-05-04\n')
    got = ingest.read_notes(p)
    assert got['held_at'] == '2026-05-04' and got['name'] == 'Sync'


def test_a_notes_file_one_byte_over_the_cap_is_refused(tmp_path, artifacts):
    p = _file(tmp_path, 'big-2026-05-04.md', b'x' * (ingest.MAX_NOTES_BYTES + 1))
    with pytest.raises(ValueError):
        ingest.read_notes(p)


@pytest.mark.xfail(strict=True, reason='router.py:223 and 230: an adapter stating only effort names '
                   'outside EFFORTS passes the allowed set to fit(), whose ok[0] at router.py:111 raises '
                   'IndexError; the model should accept none of the harness efforts instead')
def test_an_effort_list_with_no_known_level_clamps_to_nothing_not_a_crash():
    c = {'_h': {'id': 'h', 'efforts': ['high', 'turbo'],
                'models': [{'id': 'm', 'tier': 'mid', 'efforts': ['turbo']}], 'capabilities': []},
         '_a': {}, 'harness': 'h', 'model': None, 'effort': None}
    req = {'subject': 'task', 'min_model_tier': 'mid', 'effort': 'high'}
    assert R._model(c, req, {}) is None
    assert c['effort'] is None


@pytest.mark.parametrize('effort,allowed,lower,want', [
    ('xhigh', ['low', 'high'], False, 'high'),
    ('high', ['low', 'high'], True, 'low'),
    ('low', ['high'], False, 'high'),
    ('max', ['low', 'medium', 'high', 'xhigh', 'max'], False, 'max')])
def test_fit_clamps_effort_to_the_highest_allowed_at_or_below(effort, allowed, lower, want):
    assert R.fit(effort, allowed, lower) == want


@pytest.mark.parametrize('estimate,size', [(1, 'S'), (2, 'M'), (3, 'M'), (4, 'L'), (5, 'L')])
def test_size_band_boundaries_from_the_one_to_five_estimate(estimate, size):
    assert R.size_of(estimate) == size


@pytest.mark.parametrize('usage,want', [
    ({'windows': {'5h': -1.0, '7d': 30.0}}, 30.0),
    ({'windows': {'5h': float('nan')}}, None),
    ({'windows': {'5h': 50.0}, 'age_s': 200}, 55.0),
    ({'windows': {}}, None)])
def test_worst_window_drops_negative_and_nan_and_adds_the_stale_penalty(usage, want):
    assert R.worst(usage) == want


@pytest.mark.parametrize('budgets', [
    {'tokens_per_day': float('nan')}, {'tokens_per_day': float('inf')}])
def test_a_nan_or_inf_budget_counts_as_reached_never_as_free(budgets):
    account = {'ledger': {'complete': {}, 'tokens_today': 0, 'cost_today': 0, 'running': 0},
               'usage_measures': None}
    assert R._budgets(budgets, account) == 'budget reached: tokens_per_day'


@pytest.mark.parametrize('signals', [{'lex': True}, {'lex': math.inf}, {'auth': math.nan}])
def test_relevance_refuses_a_bool_or_a_non_finite_signal(signals):
    with pytest.raises(ValueError):
        P.relevance(signals)


def test_the_stale_term_is_subtracted_not_added():
    assert P.relevance({'stale': 1.0}) == -0.5


def _gathered(query, candidates, as_of='2026-11-17T00:00:00+00:00'):
    return {'query': query, 'candidates': candidates, 'excluded': [], 'missing_information': [],
            'as_of_at': as_of}


def _cand(text, level='L1'):
    return {'text': text, 'level': level, 'store': 'knowledge', 'type': 'note',
            'ref': {'kind': 'knowledge_item', 'id': 'k-' + str(len(text))},
            'observed_at': '2026-11-16T00:00:00+00:00', 'authority': 'explicit', 'stale': False,
            'source_kind': 'meeting', 'source_ref': {'id': 'm1'}, 'reason': 'r'}


def test_a_query_matches_non_ascii_text_case_folded():
    body = _gathered('RÉUNION', [_cand('Réunion de lancement')])
    got = A.select(body)
    assert got['items'] and 'matches' in got['items'][0]['reason']


def test_an_unused_level_budget_flows_down_and_an_oversize_item_is_excluded():
    small = 'alpha ' * 40
    t = tokens_estimate(small)
    assert 30 < t <= 70, t
    got = A.select(_gathered('zzz', [_cand(small, 'L1')]), limit_tokens=100)
    assert [i['tokens'] for i in got['items']] == [t]

    big = 'beta ' * 400
    got = A.select(_gathered('zzz', [_cand(big, 'L0')]), limit_tokens=100)
    assert not got['items']
    assert got['excluded'][0]['reason'].startswith('over the L0 budget')


@pytest.mark.parametrize('kw', [
    {'levels': 'L0'}, {'levels': ('L0', 'X')}, {'query': 5}, {'limit_tokens': True},
    {'limit_tokens': 0}, {'limit_tokens': 1.5}, {'limit_tokens': P.MAX_BUDGET_TOKENS + 1}])
def test_assemble_refuses_a_bad_scope_query_or_budget_before_it_reads(kw):
    with pytest.raises(ValueError):
        A.assemble(None, 'project', 'p1', **kw)


def test_a_secret_in_a_confirmed_item_never_reaches_the_memory_text(monkeypatch):
    secret = 'sk-' + 'ant-' + 'z' * 20
    pkg = SimpleNamespace(entity=SimpleNamespace(items=[{'ref': {'kind': 'knowledge_item', 'id': 'k1'}}]))
    item = SimpleNamespace(entity=SimpleNamespace(state='CONFIRMED', type='DECISION', title='Key',
                                                  text='use ' + secret))

    def fake_get(conn, cls, row_id):
        return pkg if cls is entities.ContextPackage else item

    monkeypatch.setattr(rows, 'get', fake_get)
    text = A.memory_text(None, 'pkg-1', Homes([], []))
    assert text and 'Key' in text
    assert secret not in text
