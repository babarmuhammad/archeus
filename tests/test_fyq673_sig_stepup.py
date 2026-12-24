"""fyq673: the step-up buttons key their retry on the typed PIN.

writer.PROOF_ARGS leaves step_up out of the request hash, so a retry with a
corrected PIN under the kept key replays the earlier answer and never runs the
command. Re-arm (Control) and Approve (Attention) must therefore pass the PIN as
`sig`, the same way the other typed buttons do.
"""

from pathlib import Path

SURFACES = Path(__file__).resolve().parents[1] / 'clients' / 'app' / 'src' / 'surfaces'


def test_rearm_keys_its_retry_on_the_pin():
    lines = [ln for ln in (SURFACES / 'Control.tsx').read_text(encoding='utf-8').splitlines()
             if 'label="Re-arm"' in ln]
    assert len(lines) == 1, lines
    assert "sig={stepUp === 'pin' ? pin : undefined}" in lines[0]


def test_approve_keys_its_retry_on_the_pin():
    lines = (SURFACES / 'Attention.tsx').read_text(encoding='utf-8').splitlines()
    at = [i for i, ln in enumerate(lines) if "decideBody(a, 'approve', key, extra())" in ln]
    assert len(at) == 1, at
    assert 'sig={needsPin ? pin : undefined}' in lines[at[0] + 1]


def test_hand_off_keys_its_retry_on_the_session_it_moves():
    text = (SURFACES / 'Control.tsx').read_text(encoding='utf-8')
    assert 'sig={tupleKey(x.id, harness, account, model, reason, mode)}' in text
