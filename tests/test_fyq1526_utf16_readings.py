"""fyq1526 rows F1, F3, F4: BOM-less UTF-16 text is read by the right rule.

F1: _read_prompt returns strict UTF-8 for a BOM-less UTF-16 CJK prompt, so the
    prompt comes out as mojibake with control characters.
F3: jsonstore._decode takes the best-scoring BOM-less reading, which for a
    padded file is not the JSON one, so a valid state file is quarantined.
F4: skillscan._read returns the UTF-16 readings in candidate order, so the
    report's line comes from the weaker reading.

Everything runs in tmp_path; the payloads are built at run time.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from claude_sessions import jsonstore, skillscan, system_prompt  # noqa: E402


def test_a_bomless_utf16_cjk_system_prompt_keeps_its_text(tmp_path):
    sp = tmp_path / 'system-prompt.txt'
    sp.write_bytes('你好吗\n'.encode('utf-16-le'))

    out = system_prompt.merged_system_prompt(str(sp), 'POINTER', str(tmp_path / 'out.txt'))

    assert open(out, encoding='utf-8').read() == '你好吗\n\nPOINTER'


def test_a_padded_bomless_utf16_json_loads_from_the_reading_that_parses(tmp_path):
    # In BE the pad '䄀' is the bytes 41 00 (inside a JSON string, valid), but
    # read as LE those pairs are 200 ASCII 'A': the LE reading outscores the JSON one.
    data = {'p': '䄀' * 200, 'a': 1}
    path = tmp_path / 'state.json'
    path.write_bytes(json.dumps(data, ensure_ascii=False).encode('utf-16-be'))

    assert jsonstore.load(str(path), default={}) == data
    assert path.exists()
    assert not list(tmp_path.glob('state.json.corrupt-*'))


def test_scan_reports_the_line_from_the_better_scoring_reading(tmp_path):
    # The LE reading (first in candidate order) holds the token on line 1 but scores
    # low; the BE reading scores higher and holds it on line 11.
    lo = 'Use GITHUB_TOKEN here\n'.encode('utf-16-le')
    hi = ('ok\n' * 10 + 'Use GITHUB_TOKEN there\n').encode('utf-16-be')
    (tmp_path / 'skill.md').write_bytes(lo + hi)

    findings, stats = skillscan.scan_bundle(
        str(tmp_path), [('skill.md', 'dest/skill.md', 'skill')])

    creds = [f for f in findings if f[2] == 'reads credentials']
    assert creds
    assert creds[0][4] == 11
