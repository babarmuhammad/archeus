"""diff_versions must show only the real change in a long, repetitive file (T-2441 F11).

difflib.unified_diff builds SequenceMatcher with autojunk on: past 200 lines every
line that repeats in more than 1% of the file is ignored for matching, so unchanged
lines come out as spurious -/+ pairs (44 changed lines for one edit, seed 88 below).
One edited line must give exactly one -/+ pair."""

import random

from claude_sessions import checkpoints


def _changed(diff):
    return [l for l in diff.splitlines()
            if l[:1] in '+-' and l[:3] not in ('---', '+++')]


def test_diff_versions_reports_only_the_edited_line(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    rng = random.Random(88)
    n = 300
    a = [rng.choice(['}\n', '  pass\n', '\n', 'x\n']) if rng.random() < 0.9 else f'u{i}\n'
         for i in range(n)]
    b = list(a)
    k = rng.randint(0, n - 1)
    b[k] = 'NEW\n'
    texts = {1: ''.join(a), 2: ''.join(b)}
    monkeypatch.setattr(checkpoints, 'read_version',
                        lambda sid, path, v, cfgdir=None, limit=None: texts[v])
    changed = _changed(checkpoints.diff_versions('s', 'f.txt', 1, 2))
    assert len(changed) == 2, changed
    assert changed[1] == '+NEW'
