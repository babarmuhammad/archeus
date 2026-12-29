"""Pins for owner round 51 answers that had no pinning test on pv20-int29.

Two kinds of pin: a plain test where the rule holds in the code, and a strict xfail where
the rule does not hold yet (the reason names the file and line). A strict xfail is never
made to pass here; once the code is fixed it XPASSes and the mark is removed.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from archeus.api import origin
from archeus.core.application import outcomes, public, queries
from archeus.core.domain import entities, ids
from archeus.core.homes import Homes

ROOT = Path(__file__).resolve().parents[3]


def _mission(**kw):
    base = dict(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE, title='t', objective='o')
    base.update(kw)
    return entities.Mission(**base)


def test_a_home_shaped_key_collision_keeps_both_values_under_distinct_names():
    # owner Q141: two keys that scrub to one name stay two fields, the second as `name #2`
    homes = Homes(registered_homes=['C:/Users/ada'])
    out = public.system_value({'C:/Users/ada/x': 1, 'C:/users/ada/x': 2}, homes)
    assert len(out) == 2 and sorted(out.values()) == [1, 2]
    assert all(k.startswith('its home/x') for k in out), out


def test_a_mission_title_and_objective_have_their_limits():
    # owner r51 batch 6: title at most 200 characters, objective at most 10,000
    assert len(_mission(title='t' * 200).title) == 200
    with pytest.raises(ValueError, match='longer than 200'):
        _mission(title='t' * 201)
    with pytest.raises(ValueError, match='longer than 10000'):
        _mission(objective='o' * 10_001)


def test_a_mission_title_with_a_line_break_or_control_is_refused():
    # owner r51 batch 2: names and titles are single-line by contract
    with pytest.raises(ValueError, match='control character'):
        _mission(title='a\nb')
    with pytest.raises(ValueError, match='control character'):
        _mission(title='a\x07b')


def test_an_execution_that_ends_before_it_starts_is_refused():
    # owner r51 batch 6: ended_at before started_at is refused
    with pytest.raises(ValueError, match='ended_at is before started_at'):
        entities.Execution(id=ids.new_id('execution'), task_id=ids.new_id('task'),
                           mission_id=ids.new_id('mission'), plan_id=ids.new_id('plan'),
                           attempt=1, state='ENDED_OK',
                           started_at='2026-11-18T10:00:00+00:00',
                           ended_at='2026-11-18T09:00:00+00:00')


def test_the_pv20_docs_say_activate_has_no_production_caller():
    # owner r51 batch 5: design doc :52 and threat model :212 name what must exist first
    design = (ROOT / 'docs/architecture/pv20-execution-isolation-design.md').read_text(encoding='utf-8')
    threat = (ROOT / 'docs/architecture/pv20-threat-model.md').read_text(encoding='utf-8')
    for text in (design.splitlines()[51], threat.splitlines()[211]):
        assert 'activate_pv20' in text and 'no production caller' in text
        assert 'Before its first caller' in text


@pytest.mark.xfail(strict=True, reason='origin.py:15 ORIGIN_ENFORCEMENT_ENABLED is still False; '
                   'owner r51 batch 5 asked for it on by default (test_api_origin.py:94 pins False)')
def test_origin_enforcement_is_on_by_default():
    assert origin.ORIGIN_ENFORCEMENT_ENABLED is True


def _search_hits(monkeypatch, needle, *titles, limit=None):
    rows = [SimpleNamespace(entity=SimpleNamespace(title=t), view={'id': 'k%d' % i, 'title': t})
            for i, t in enumerate(titles)]
    monkeypatch.setattr(queries.rows, 'listed',
                        lambda conn, cls: rows if cls is entities.KnowledgeItem else [])
    monkeypatch.setattr(queries, 'view', lambda r: r.view)
    kw = {} if limit is None else {'limit': limit}
    return [k['title'] for k in queries.search(None, needle, homes=Homes(), **kw)['knowledge']]


def test_search_finds_fullwidth_and_ligature_forms_by_their_plain_form(monkeypatch):
    # owner r51 batch 4, answer 200d: NFKC on the needle and on the stored title
    assert _search_hits(monkeypatch, 'ｆｉｌｅ', 'file') == ['file']
    assert _search_hits(monkeypatch, 'file', 'ﬁle') == ['ﬁle']


def test_search_casefolds_so_eszett_matches_its_upper_case_form(monkeypatch):
    assert _search_hits(monkeypatch, 'STRASSE', 'Straße map') == ['Straße map']


def test_search_matches_whole_unicode_words_only(monkeypatch):
    assert _search_hits(monkeypatch, 'cat', 'concatenate', 'Cat food') == ['Cat food']


def test_search_with_no_word_in_the_needle_finds_nothing(monkeypatch):
    # an empty word set is a subset of every title: it must not match them all
    assert _search_hits(monkeypatch, '!!!', 'Cat food', '!!! alert') == []


def test_search_matches_accented_words_as_whole_words(monkeypatch):
    assert _search_hits(monkeypatch, 'éa', 'ëa') == []
    assert _search_hits(monkeypatch, 'été', 'Été plan') == ['Été plan']


def test_search_needs_every_word_of_the_needle(monkeypatch):
    assert _search_hits(monkeypatch, 'alpha beta', 'alpha gamma') == []


def test_search_with_a_negative_limit_answers_nothing(monkeypatch):
    assert _search_hits(monkeypatch, 'cat', 'cat a', 'cat b', limit=-1) == []


@pytest.mark.xfail(strict=True, reason='outcomes.py:64 by_model skips every charged=False row, so '
                   'a failure before spawn is in no group; owner r51 batch 6 says it counts as '
                   'a failure but not as a call')
def test_by_model_counts_a_failure_before_spawn_as_a_failure_not_a_call(monkeypatch):
    tables = {
        'Task': [SimpleNamespace(id='t1', kind='k')],
        'Verification': [],
        'Execution': [SimpleNamespace(id='e1', task_id='t1', mission_id='m1', model='mod',
                                      effort='low', state='ENDED_ERROR', charged=False,
                                      stop_reason='spawn')],
    }
    monkeypatch.setattr(outcomes.rows, 'where', lambda conn, cls, **eq: [
        SimpleNamespace(entity=e) for e in tables.get(cls.__name__, ())])
    conn = SimpleNamespace(execute=lambda *a, **k: [])
    (g,) = outcomes.by_model(conn)
    assert (g['executions'], g['failed']) == (0, 1)


def test_a_tag_character_outside_a_subdivision_flag_is_dropped():
    # owner r51 (gate7 reconciliation): tag characters survive only inside a whole flag
    from claude_sessions import render
    assert render.clean('x\U000e0061y') == 'xy'
    assert render.clean('England \U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f') \
        == 'England \U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f'
