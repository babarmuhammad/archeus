"""P74 must be a killable mutant: its replacement may not re-spread the card body (T-2435 #1)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = (ROOT / 'tools' / 'mutate_p19.py').read_text(encoding='utf-8')


def test_p74_replacement_does_not_respread_the_body():
    assert '...pickFields(body, MISSION_FIELDS), ...body,' not in TOOL


def test_p74_replacement_drops_the_preferences():
    assert "{ ...pickFields({}, MISSION_FIELDS), expected_version: m.data?.version, idempotency_key: key, step_up: pin })" in TOOL
