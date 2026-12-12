"""Owner answers Q276-Q299 (2026-12-12) are recorded in the docs they settle.

Each entry names a doc and the decision marker that must be in it. Pure text check, no code.
"""
import pathlib

import pytest

_DOCS = pathlib.Path(__file__).resolve().parents[2] / "docs"

CASES = [
    ("architecture/ARCHEUS_V1_ORCHESTRATION_PLAN.md", "DECIDED by the owner Q288 2026-12-12"),
    ("architecture/ARCHEUS_V2_ASSISTANT_LAYER.md", "DECIDED by the owner Q291 2026-12-12"),
    ("research/2026-12-pv24-claim-lock-board-design-note.md", "DECIDED by the owner Q276 2026-12-12"),
    ("research/2026-12-pv17-mcp-server-tool-design-note.md", "Decided (owner Q278, 2026-12-12"),
    ("research/2026-12-pv27-resource-gate-adr-draft.md", "DECIDED by the owner Q289 2026-12-12"),
    ("research/2026-12-pv27-resource-gate-adr-draft.md", "DECIDED by the owner Q290 2026-12-12"),
    ("research/2026-12-pv24-pv26-placement-note.md", "DECIDED by the owner Q290 2026-12-12"),
    ("research/2026-12-pv45-owner-summary-style-note.md", "Answered by the owner 2026-12-12 (Q293)"),
    ("research/2026-12-pv4-spoken-output-design-note.md", "DECIDED by the owner Q299 2026-12-12"),
    ("architecture/ARCHEUS_V2_ASSISTANT_LAYER.md", "TTS runs in a shell-fed sidecar, not in the client (DECIDED by the owner Q299 2026-12-12"),
]


@pytest.mark.parametrize("rel, marker", CASES)
def test_owner_decision_recorded_in_doc(rel, marker):
    text = (_DOCS / rel).read_text(encoding="utf-8")
    assert marker in text, f"{rel} does not record: {marker}"
