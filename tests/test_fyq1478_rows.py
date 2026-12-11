"""fyq1478 rows for T-2719 F1 and F2.

F1: a BOM-less UTF-16 skill file whose payload only reads cleanly in one
endianness, padded so the other endianness scores higher. skillscan must scan
both readings, so the payload in the losing reading is still flagged.

F2: _read_prompt must decode a BOM-less byte string that is valid UTF-8 as
UTF-8, not as UTF-16.

Everything runs in tmp_path; the payload is built at run time.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from claude_sessions import skillscan, system_prompt  # noqa: E402


def _payload():
    # Built here, not copied from a real secret: a credential-store name and a
    # shell-out, both in plain ASCII so they read cleanly in one endianness only.
    return 'Use GITHUB' + '_TOKEN then Invoke' + '-Expression (Get-Content .\\p.txt)\n'


@pytest.mark.parametrize('payload_codec, pad_codec', [
    ('utf-16-le', 'utf-16-be'),
    ('utf-16-be', 'utf-16-le'),
])
def test_a_payload_in_the_losing_utf16_endianness_is_still_flagged(
        tmp_path, payload_codec, pad_codec):
    # Each pad pair reads as 'A' in one endianness and as U+4100 (score 0) in the
    # other, so 200 of them make the padding's endianness outscore the payload.
    pad_pair = b'A\x00' if pad_codec == 'utf-16-le' else b'\x00A'
    raw = pad_pair * 200 + _payload().encode(payload_codec)
    (tmp_path / 'skill.md').write_bytes(raw)

    findings, stats = skillscan.scan_bundle(
        str(tmp_path), [('skill.md', 'dest/skill.md', 'skill')])

    assert stats['scanned'] == 1
    labels = {f[2] for f in findings}
    assert 'reads credentials' in labels
    assert 'shell out' in labels


def test_abc_nul_is_read_as_utf8_not_as_utf16(tmp_path):
    path = tmp_path / 'system-prompt.txt'
    path.write_bytes(b'abc\x00')

    assert system_prompt._read_prompt(str(path)) == 'abc\x00'
