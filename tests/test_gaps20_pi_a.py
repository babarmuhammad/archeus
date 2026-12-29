"""T-1642: claude_sessions/pi.py:357-394 declared-model readers at ff69adf0.

Selected candidates, not measured coverage. Closest existing assertion:
tests/test_harnesses.py:815 writes a non-JSON models.json and expects []. No
test runs _declared_models or _declared_contexts on a well-formed-JSON but
malformed-shape file. tests/test_gaps3_claude_sessions_pi_a.py names both
readers only inside a Sandbox seam that replaces them with a raising function.
"""

import json
import os

import pytest

from claude_sessions import pi


def _write(home, data):
    os.makedirs(home, exist_ok=True)
    text = data if isinstance(data, str) else json.dumps(data)
    with open(os.path.join(home, 'models.json'), 'w', encoding='utf-8') as f:
        f.write(text)
    return home


@pytest.mark.parametrize('payload, expected', [
    ([], []),
    ({'providers': [{'models': [{'id': 'x'}]}]}, []),
    ({'providers': {'bad': 'str', 'good': {'models': [{'id': 'm1'}]}}}, ['m1']),
    ({'providers': {'good': {'models': ['m0', {'id': 'm1'}]}}}, ['m1']),
])
def test_declared_models_skips_malformed_entries(tmp_path, payload, expected):
    assert pi._declared_models(_write(str(tmp_path), payload)) == expected


def test_declared_contexts_root_guard_but_provider_unguarded(tmp_path):
    home = _write(str(tmp_path), {'providers': {
        'bad': 'str', 'good': {'models': [{'id': 'm1', 'contextWindow': 1000}]}}})
    assert pi._declared_contexts(home) == {'good/m1': 1000}


def test_declared_contexts_rejects_bool_window(tmp_path):
    home = _write(str(tmp_path), {'providers': {'o': {'models': [
        {'id': 'm', 'contextWindow': True}]}}})
    assert pi._declared_contexts(home) == {}


def test_declared_readers_missing_and_invalid_file_are_empty(tmp_path):
    missing = str(tmp_path / 'nothing-here')
    assert pi._declared_models(missing) == []
    assert pi._declared_contexts(missing) == {}
    not_json = _write(str(tmp_path / 'junk'), 'not json at all')
    assert pi._declared_models(not_json) == []
    assert pi._declared_contexts(not_json) == {}
    empty_list = _write(str(tmp_path / 'list'), {'providers': []})
    assert pi._declared_models(empty_list) == []
    assert pi._declared_contexts(empty_list) == {}


def test_declared_models_skips_missing_id(tmp_path):
    home = _write(str(tmp_path), {'providers': {'p': {'models': [
        {'name': 'no-id'}, {'id': ''}, {'id': 'm2'}, None]}}})
    assert pi._declared_models(home) == ['m2']
