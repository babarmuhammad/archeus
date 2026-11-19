"""Round 52 probes for the T-2228 follow-ups (Qwen review items 1 and 2).

Each probe is a strict xfail: it documents a defect that is still open. Remove
the marker in the fix commit that closes it."""

import os
import sys
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import models, sessions


@pytest.mark.xfail(strict=True, reason="models.status() hardcodes error='' and fetch() never persists its error")
def test_status_carries_the_last_fetch_error(monkeypatch, tmp_path):
    monkeypatch.setattr(models, '_cache_path', lambda: str(tmp_path / 'archeus-models.json'))
    monkeypatch.setattr(models, '_token', lambda: 'tok-fake')
    monkeypatch.setattr(models._c, 'load_settings', lambda: {})

    def offline(req, timeout=0):
        raise urllib.error.URLError('no route')
    monkeypatch.setattr(models.urllib.request, 'urlopen', offline)

    assert models.fetch(refresh=True)['error'] != ''
    assert 'no route' in models.status()['error']


@pytest.mark.xfail(strict=True, reason="load_extra_paths keeps '#' lines that read_extra_paths skips")
def test_load_extra_paths_skips_comment_lines(tmp_path):
    (tmp_path / 'extra-paths.txt').write_text('# my note\nC:\\tools\n', encoding='utf-8')
    assert sessions.load_extra_paths(str(tmp_path)) == ['C:\\tools']
