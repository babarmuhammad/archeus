"""Triage pins for the Qwen review T-2562 (round-52 part 3) and fyq1054.

Red before the fix: the two slash tests. The launcher rows moved to
test_appcontainer_launch.py with the journalled launch (fyq1770).
"""

import ast
import json
import pathlib

from archeus.core.application import slash
from archeus.core.domain import entities, ids
from archeus.infra.db import rows


def test_by_name_resolves_the_name_in_any_case():
    assert slash.by_name('HELP') is slash.by_name('help')


def test_the_registry_invariant_is_not_an_assert():
    tree = ast.parse(pathlib.Path(slash.__file__).read_text(encoding='utf-8'))
    assert not [n for n in tree.body if isinstance(n, ast.Assert)]


def _mission_record(**over):
    body = {'id': ids.new_id('mission'), 'workspace_id': ids.GLOBAL_WORKSPACE,
            'title': 't', 'objective': 'o'}
    body.update(over)
    record = {'body': json.dumps(body), 'version': 1, 'created_at': '2026-11-17T10:00:00.000Z',
              'updated_at': '2026-11-17T10:00:00.000Z', 'created_by': 'x', 'updated_by': 'x'}
    return record


# owner answer 109: a stored falsy non-list success_criteria reads as no criteria
def test_a_stored_falsy_scalar_reads_as_no_criteria():
    mission = rows.decode(entities.Mission, _mission_record(success_criteria=0)).entity
    assert mission.success_criteria == ()
