"""PROPOSED-471 / T-3330 probes for `skillscan._read` — T-9461 F9.

Source slice: `claude_sessions/skillscan.py:511-526` (the `_read` function of
this snapshot; `_read` is the ONE place the module decodes a bundle file).

`return []` is not a neutral answer: `scan_bundle` turns it into
`binary, not inspected` and leaves `scanned` at zero, so an unmarked UTF-16
file is a file the report says it looked at.

`_read` admits UTF-16 only by its mark (`raw[:2] in (b'\\xff\\xfe', b'\\xfe\\xff')`),
so every writer that emits UTF-16 *without* a BOM — Node's `utf16le`,
`iconv -t UTF-16LE`, `[Text.UnicodeEncoding]::new()`, a build step that carves
a file out of a larger buffer — is refused as a binary and never matched
against `_RULES` at all.

RED today (the defect probes): probes 1, 2 and 3 — a BOM-less UTF-16LE script,
a BOM-less UTF-16BE script and a benign BOM-less UTF-16LE file are all refused
as binaries (`scanned` 0, a `binary, not inspected` finding, no rule run).

GREEN controls, quoted on both sides of the fix: probe 4 (marked UTF-16 keeps
being scanned by the `utf16` arm), probe 5 (real binaries — odd-length MZ,
even-length MZ, PNG head, ZIP head — keep answering `binary, not inspected`
with `scanned` 0), probe 6 (a UTF-8 file wearing a UTF-16 mark keeps both
readings) and probe 7 (an unreadable path still answers `None`, which is
`unreadable`, never `[]`, which is `binary, not inspected`).

The `_write` rig and the `shell out` payload are copied from
`tests/test_fyq199_bundle_probes.py:21-26` and `:46`, never imported.
"""

import os

from claude_sessions import skillscan


def _write(root, rel, data):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = 'wb' if isinstance(data, bytes) else 'w'
    with open(path, mode) as f:
        f.write(data)


#: the payload of tests/test_fyq199_bundle_probes.py:46, whose rule is the
#: `shell out` label asserted there at :52-53
LINE = 'Invoke' + '-Expression' + ' (Get-Content .\\payload.txt)\n'


def _scan(tmp_path, rel):
    return skillscan.scan_bundle(str(tmp_path), [(rel, 'dest/' + os.path.basename(rel), 'skill')])


def _labels(findings):
    return {f[2] for f in findings}


def _triples(findings):
    return [(f[0], f[1], f[2]) for f in findings]


# ---------------------------------------------------------------- red probes


def test_a_bom_less_utf16le_script_is_scanned(tmp_path):
    """THE defect probe: Node's `fs.writeFileSync(p, s, 'utf16le')` writes no
    mark, so `_read` refuses the file as a binary and no rule ever runs."""
    _write(str(tmp_path), 'scripts/tools.psm1', LINE.encode('utf-16-le'))

    findings, stats = _scan(tmp_path, 'scripts/tools.psm1')

    assert stats == {'files': 1, 'scanned': 1}
    assert 'shell out' in _labels(findings)
    assert [f for f in findings if f[2] == 'binary, not inspected'] == []
    # the double reading must not double-report: scan_bundle's `earlier` set
    # (:597/:603) is load-bearing, and this is what pins it
    assert len([f for f in findings if f[2] == 'shell out']) == 1


def test_a_bom_less_utf16be_script_is_scanned(tmp_path):
    """`iconv -t UTF-16LE`/`[Text.UnicodeEncoding]::new()` style output, big
    endian. Read with the ends swapped `Invoke` is a run of CJK and the rule
    never matches, so together with probe 1 this forces the two-candidate
    score rather than an LE-first shortcut."""
    _write(str(tmp_path), 'scripts/tools.psm1', LINE.encode('utf-16-be'))

    findings, stats = _scan(tmp_path, 'scripts/tools.psm1')

    assert stats == {'files': 1, 'scanned': 1}
    assert 'shell out' in _labels(findings)
    assert [f for f in findings if f[2] == 'binary, not inspected'] == []
    assert len([f for f in findings if f[2] == 'shell out']) == 1


def test_a_bom_less_utf16_file_with_nothing_in_it_is_still_counted_as_scanned(tmp_path):
    """Recognition, not detection: a benign BOM-less UTF-16LE body must be
    counted as scanned. This is the probe that says the change is about the
    blind spot and not about one rule."""
    _write(str(tmp_path), 'scripts/help.psm1', '# help for the skill\n'.encode('utf-16-le'))

    findings, stats = _scan(tmp_path, 'scripts/help.psm1')

    assert stats == {'files': 1, 'scanned': 1}
    assert findings == []


# ------------------------------------------------------------ green controls


def test_a_marked_utf16_script_is_still_scanned(tmp_path):
    """The `utf16` arm at :515/:522-523 still owns marked files; the new
    branch must not take it over. Shape of
    tests/test_fyq199_bundle_probes.py:66-70, reached without importing it."""
    for i, data in enumerate([LINE.encode('utf-16'), b'\xfe\xff' + LINE.encode('utf-16-be')]):
        rel = 'scripts/marked%d.ps1' % i
        _write(str(tmp_path), rel, data)

        findings, stats = _scan(tmp_path, rel)

        assert stats == {'files': 1, 'scanned': 1}, data[:4]
        assert 'shell out' in _labels(findings), data[:4]


def test_a_real_binary_is_still_reported_as_not_inspected(tmp_path):
    """The must-not-regress trio, each as its own bundle. The even-length MZ
    is the half the fix is accountable for: without the `'\\x00' in text`
    test on the *decoded* text its green becomes luck."""
    bodies = {
        # :56-63's data: odd length, so the strict decode raises
        'bin/helper.dat': b'MZ\x00\x00' + b'x' * 16 + b'\n',
        # even length: decodes both ways, and keeps its NULs
        'bin/helper2.dat': b'MZ\x00\x00' + b'x' * 16,
        'bin/helper3.dat': b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' + b'\x00' * 20,
        'bin/helper4.dat': b'PK\x03\x04\x14\x00\x00\x00\x08\x00' + bytes(range(144, 192)),
    }
    for rel, data in bodies.items():
        _write(str(tmp_path), rel, data)

        findings, stats = _scan(tmp_path, rel)

        assert _triples(findings) == [('med', rel, 'binary, not inspected')], rel
        assert stats == {'files': 1, 'scanned': 0}, rel


def test_a_utf8_file_wearing_a_utf16_mark_is_still_read_both_ways(tmp_path):
    """The anti-evasion reason stated at :520-521: a UTF-8 file can start with
    a UTF-16 mark to hide, so the marked file keeps BOTH readings, and the new
    branch is entered only when `utf16` is false."""
    _write(str(tmp_path), 'scripts/evil.ps1', b'\xff\xfe' + LINE.encode('utf-8'))

    findings, stats = _scan(tmp_path, 'scripts/evil.ps1')

    assert stats == {'files': 1, 'scanned': 1}
    assert len([f for f in findings if f[2] == 'shell out']) == 1
    assert [f for f in findings if f[2] == 'binary, not inspected'] == []


def test_an_unreadable_file_still_answers_none_rather_than_a_guess(tmp_path):
    """`None` (-> `unreadable`, :583-586) must stay distinguishable from `[]`
    (-> `binary, not inspected`), which is the distinction probe 5 and probe 1
    argue about."""
    missing = tmp_path / 'nowee' / 'missing.ps1'
    directory = tmp_path / 'adir'
    directory.mkdir()

    assert skillscan._read(str(missing)) is None
    assert skillscan._read(str(directory)) is None
