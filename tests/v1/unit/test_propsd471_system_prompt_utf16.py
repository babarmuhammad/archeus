"""T-3329 — finding F4 of T-9461: `system_prompt._read_prompt` chooses the
encoding by sniffing for a BOM only, so a BOM-less UTF-16 `system-prompt.txt`
is decoded as UTF-8 and its non-ASCII words are dropped out of the text handed
to Claude.

The slice under probe, as it stands at card time (claude_sessions/system_prompt.py:10-14):

        def _read_prompt(path):
            with open(path, 'rb') as f:
                raw = f.read()
            enc = 'utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig'
            return raw.decode(enc, errors='ignore').strip()

`errors='ignore'` makes the wrong decode invisible: a UTF-16LE ASCII body
survives review while every accented word is deleted, and a UTF-16BE body
reaches the prompt with NULs between its letters.

RED today: probe 1 (BOM-less UTF-16LE keeps its words), probe 2 (BOM-less
UTF-16BE keeps its words and carries no NUL), probe 3 (BOM-less pure-ASCII
UTF-16 picks the readable endianness, both directions) and probe 6 (the
`ai_generate_system_prompt` caller sees the same words). GREEN controls,
quoted green before and after: probe 4 (BOM'd UTF-16 both ways) and probe 5
(utf-8-sig, plain UTF-8 and the non-text refusal pinned as a characterisation).

Rigs are COPIED, never imported: the merge rig from
tests/v1/unit/test_gaps27_cs_context_inject_models_b.py:153-160 and the
regenerator rig from tests/test_fyq430_rows.py:88-94. No subprocess, no
network, no thread, no sleep; every path is under tmp_path.
"""

import pytest

from claude_sessions import system_prompt

BODY = 'Rule one: Crème — naïve ✓\n'


def _merge(tmp_path, body_bytes):
    """Copy of the gaps27 rig: write the base with write_bytes, call
    merged_system_prompt directly, read the merged file back as BYTES decoded
    with utf-8 so the assertion sees what Claude would be handed."""
    base = tmp_path / 'system-prompt.txt'
    base.write_bytes(body_bytes)
    out = tmp_path / 'merged.txt'
    system_prompt.merged_system_prompt(str(base), 'POINTER', str(out))
    return out.read_bytes().decode('utf-8')


# ── probe 1 (RED today): BOM-less UTF-16LE — the silent word-loss ─────────────

def test_a_bom_less_utf16le_prompt_keeps_its_words(tmp_path):
    text = _merge(tmp_path, BODY.encode('utf-16-le'))
    assert 'Crème' in text
    assert 'naïve' in text
    assert '✓' in text
    assert 'Rule one' in text
    assert '\x00' not in text
    assert 'POINTER' in text


# ── probe 2 (RED today): BOM-less UTF-16BE — NUL-interleaved letters ─────────

def test_a_bom_less_utf16be_prompt_keeps_its_words_and_carries_no_nul(tmp_path):
    text = _merge(tmp_path, BODY.encode('utf-16-be'))
    assert 'Crème' in text
    assert 'naïve' in text
    assert '✓' in text
    assert 'Rule one' in text
    assert '\x00' not in text
    assert 'POINTER' in text


# ── probe 3 (RED today): pure ASCII both ways — the tie-break, not one guess ──

@pytest.mark.xfail(strict=True, reason=(
    'fyq1478 T-2719 F2: UTF-8 is tried first, so a pure-ASCII BOM-less UTF-16 '
    'prompt is valid UTF-8 with NULs and is no longer guessed as UTF-16; '
    'coordinator deferral, conflicts with this pin (not an owner answer)'))
def test_a_bom_less_pure_ascii_utf16_prompt_picks_the_readable_endianness(tmp_path):
    for cand in ('utf-16-le', 'utf-16-be'):
        text = _merge(tmp_path, 'Rule one\n'.encode(cand))
        assert text == 'Rule one\n\nPOINTER', cand
        assert '\u5200' not in text, cand
        assert all(ord(c) < 0x80 for c in text), cand


# ── probe 4 (GREEN control): the BOM arm must keep its exact work ─────────────

def test_a_bom_utf16_prompt_still_reads_both_ways(tmp_path):
    for raw in (BODY.encode('utf-16'), b'\xfe\xff' + BODY.encode('utf-16-be')):
        text = _merge(tmp_path, raw)
        assert text == BODY.strip() + '\n\nPOINTER'
        assert '\x00' not in text


# ── probe 5 (GREEN control): the utf-8 arms do not move; binaries refused ─────

def test_a_utf8_prompt_is_read_exactly_as_before(tmp_path):
    text = _merge(tmp_path, 'Crème\n'.encode('utf-8-sig'))
    assert '\ufeff' not in text
    assert text == 'Crème\n\nPOINTER'
    text = _merge(tmp_path, 'Crème\n'.encode('utf-8'))
    assert text == 'Crème\n\nPOINTER'
    # Characterisation, not a claim: the heuristic must REFUSE this body and
    # hand back exactly what today's line produces — the expression computed
    # here, not a value the fix invents.
    raw = b'MZ\x00\x00\x00\x00' + bytes(range(256)) * 2
    expected = raw.decode('utf-8-sig', errors='ignore').strip() + '\n\n' + 'POINTER'
    assert _merge(tmp_path, raw) == expected


# ── probe 6 (RED today): the second caller — the regenerator's 'existing' ─────

def test_the_reader_that_hands_the_regenerator_its_existing_text_sees_the_same_words(
        tmp_path, monkeypatch):
    from claude_sessions import memory
    sp = tmp_path / 'system-prompt.txt'
    sp.write_bytes(BODY.encode('utf-16-le'))
    sent = []
    monkeypatch.setattr(system_prompt, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(system_prompt, 'text_input', lambda *a, **kw: '')
    monkeypatch.setattr(system_prompt, '_cls', lambda: None)
    monkeypatch.setattr(system_prompt, 'pause', lambda *a, **kw: None)
    monkeypatch.setattr(system_prompt, 'flash', lambda *a, **kw: None)
    monkeypatch.setattr(memory, '_claude_stdin',
                        lambda prompt, *a, **kw: sent.append(prompt) or '')
    monkeypatch.setattr(memory, 'last_call_cancelled', False, raising=False)
    system_prompt.ai_generate_system_prompt(str(sp), 'proj', str(tmp_path), str(tmp_path))
    assert sent
    assert 'Crème' in sent[0]
    assert 'naïve' in sent[0]
    assert '✓' in sent[0]
    assert 'Rule one' in sent[0]
    assert '\x00' not in sent[0]
