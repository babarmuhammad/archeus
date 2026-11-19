"""R52 hunt W probes: second look at the smaller claude_sessions modules.

Four strict xfails name real defects with a real trigger. Each is flipped to a
plain test by its own fix commit. The fifth (a nested generic directory name in
the deny-rules generator) is a product decision and stays a strict xfail.

Every ESC and OSC byte is built from fragments here, never written as a whole
attack string.
"""

import pytest

from harness import Sandbox
from claude_sessions import denygen, diffview, loops, review, transcript

ESC = '\x1b'
OSC = ESC + ']' + '52;c;' + 'ZWNobw==' + '\x07'


class _Result:
    def __init__(self, rc, out='', err=''):
        self.returncode = rc
        self.stdout = out
        self.stderr = err


def _posix_crontab(monkeypatch, listing):
    calls = []

    def fake_run(argv, **kw):
        calls.append(list(argv))
        if argv == ['crontab', '-l']:
            return listing
        return _Result(0)

    monkeypatch.setattr(loops.proc, 'run', fake_run)
    monkeypatch.setattr(loops.proc, 'WINDOWS', False)
    return calls


# ── loops: a failed crontab listing must not become an empty crontab ─────────

@pytest.mark.xfail(strict=True, reason="loops._cron_write ignores the crontab -l "
                   "return code, so a permission error reads as an empty crontab "
                   "and crontab - replaces the user's whole table")
def test_a_failed_crontab_listing_is_refused_and_nothing_is_written(monkeypatch):
    calls = _posix_crontab(monkeypatch, _Result(1, '', 'crontab: permission denied'))
    ok, _msg = loops._cron_write('abc12345', 0, None)
    assert ok is False
    assert ['crontab', '-'] not in calls


def test_a_missing_crontab_still_starts_a_new_one(monkeypatch):
    calls = _posix_crontab(monkeypatch, _Result(1, '', 'no crontab for user'))
    ok, _msg = loops._cron_write('abc12345', 15, ['archeus', '--loop-run', 'abc12345'])
    assert ok is True
    assert ['crontab', '-'] in calls


# ── review: model-supplied fields reach the terminal unescaped ───────────────

def _review_with(**fields):
    finding = {'file': 'a.py', 'line': 1, 'severity': 'high', 'category': 'bug',
               'confidence': 90, 'summary': 'short', 'detail': ''}
    finding.update(fields)
    return {'findings': [finding], 'empty': False, 'raw_count': 1, 'min': 80}


@pytest.mark.xfail(strict=True, reason="review.render_lines prints file, category and "
                   "severity raw, so an OSC sequence in a model-echoed field reaches "
                   "the TTY through review_cli")
@pytest.mark.parametrize('field', ['file', 'category', 'severity'])
def test_review_lines_carry_no_escape_from_a_model_field(field):
    text = '\n'.join(review.render_lines(_review_with(**{field: 'x' + OSC})))
    assert ESC + ']' not in text


# ── transcript: the info header is not passed through the pager sanitiser ────

@pytest.mark.xfail(strict=True, reason="transcript.metadata_lines puts the model names "
                   "and the branch into the header raw, and pager frames header_lines "
                   "without sgr_safe, so an OSC in either reaches the screen")
@pytest.mark.parametrize('stats', [
    {'models': ['m' + OSC], 'count': 1},
    {'branch': 'main' + OSC, 'count': 1},
])
def test_session_info_header_carries_no_escape(monkeypatch, tmp_path, stats):
    Sandbox(monkeypatch, tmp_path)
    text = '\n'.join(transcript.metadata_lines(stats, 'name', 'sid'))
    assert ESC + ']' not in text


# ── diffview: a damaged change index is overwritten and its history lost ─────

@pytest.mark.xfail(strict=True, reason="diffview.record reads index.json with a "
                   "lenient loader that drops unparseable content and then writes "
                   "a new index over it, so the damaged history is gone")
def test_recording_a_change_keeps_a_damaged_index_on_disk(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    snap = tmp_path / '.archeus' / 'snapshots'
    snap.mkdir(parents=True)
    damaged = '[{"ts": 1, "key": "claude_md", "added": 5, "removed": 2},'
    (snap / 'index.json').write_text(damaged, encoding='utf-8')
    assert diffview.record(str(tmp_path), None, 'claude_md', 'a\n', 'b\n')
    survivors = [p for p in snap.rglob('*') if p.is_file()
                 and damaged in p.read_text(encoding='utf-8', errors='ignore')]
    assert survivors, 'the damaged index was overwritten with no copy kept'


# ── denygen: a source folder named like a build output is denied ─────────────

@pytest.mark.xfail(strict=True, reason="OWNER QUESTION: denygen.scan_heavy matches "
                   "generic names (build, out, dist, target, vendor) at any depth, so "
                   "a source folder src/build gets Read(src/build/**)")
def test_a_source_folder_named_build_is_not_denied(tmp_path):
    (tmp_path / 'src' / 'build').mkdir(parents=True)
    (tmp_path / 'src' / 'build' / 'app.py').write_text('code', encoding='utf-8')
    rules = [pat for pat, _why in denygen.scan_heavy(str(tmp_path))]
    assert not any(pat.startswith('Read(src/build') for pat in rules)
