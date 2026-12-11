"""fyq1378 (triage r67 T-2698 F1/F2, T-2700 F1/F3): a failed .prev read aborts a restore
and leaves the live file alone; a restore writes back the bytes it read, CRLF and CR
included; an adapter error keeps its shape scrub on both lanes; the models, note and
usage reads of an adapter sit inside the containment that guards its capabilities call."""
import os
from types import SimpleNamespace

import pytest

from archeus.core import ports
from archeus.core.application import calls, resources as R
from claude_sessions import diffview
from v1.conftest import archeus_home  # noqa: F401
from v1.integration.conftest import db  # noqa: F401
from v1.integration.test_routing import Rig
from v1.integration.test_t144_leak_sweep import HomeCaller

HOME = 'D:/srv/accounts/z'


def _record(proj, old, new):
    diffview.record(proj, '', 'claude_md', old, new)
    return diffview.versions(proj, '', 'claude_md')[0]['ts']


def _version_path(proj, ts):
    for d in diffview._candidate_dirs(proj, ''):
        for vts, p in diffview._version_files(d, 'claude_md'):
            if vts == ts:
                return p
    raise AssertionError('no version file')


def test_a_version_that_cannot_be_read_aborts_the_restore_and_keeps_the_live_file(tmp_path):
    proj = str(tmp_path)
    with open(os.path.join(proj, 'CLAUDE.md'), 'w', encoding='utf-8', newline='') as f:
        f.write('live text\n')
    ts = _record(proj, 'old text\n', 'live text\n')
    p = _version_path(proj, ts)
    os.remove(p)
    os.mkdir(p)                                  # open() on a directory fails: unreadable .prev

    ok, _ = diffview.restore(proj, '', 'claude_md', ts)

    assert not ok
    with open(os.path.join(proj, 'CLAUDE.md'), 'rb') as f:
        assert f.read() == b'live text\n'


@pytest.mark.parametrize('old_b', [b'a\r\nb\r\n', b'a\rb\r', b'a\r\nb\n'])
def test_a_restore_writes_back_the_exact_line_endings_it_read(tmp_path, old_b):
    proj = str(tmp_path)
    with open(os.path.join(proj, 'CLAUDE.md'), 'wb') as f:
        f.write(b'new text\n')
    ts = _record(proj, old_b.decode('utf-8', 'surrogateescape'), 'new text\n')

    ok, _ = diffview.restore(proj, '', 'claude_md', ts)

    assert ok
    with open(os.path.join(proj, 'CLAUDE.md'), 'rb') as f:
        assert f.read() == old_b


def test_identical_lf_bytes_are_already_at_that_version(tmp_path):
    proj = str(tmp_path)
    with open(os.path.join(proj, 'CLAUDE.md'), 'wb') as f:
        f.write(b'v1\n')
    ts = _record(proj, 'v1\n', 'v2\n')

    assert diffview.restore(proj, '', 'claude_md', ts) == (True, 'already at that version')


def test_an_eol_only_difference_is_a_real_change_to_restore(tmp_path):
    proj = str(tmp_path)
    with open(os.path.join(proj, 'CLAUDE.md'), 'wb') as f:
        f.write(b'a\nb\n')
    ts = _record(proj, 'a\r\nb\r\n', 'a\nb\n')

    ok, msg = diffview.restore(proj, '', 'claude_md', ts)

    assert ok and msg != 'already at that version'
    with open(os.path.join(proj, 'CLAUDE.md'), 'rb') as f:
        assert f.read() == b'a\r\nb\r\n'


class _NoteBoom(HomeCaller):
    """An adapter whose models_note is not a str: redact() raises TypeError on it."""

    def capabilities(self, ref=None):
        if ref is None:
            return super().capabilities(ref)
        return SimpleNamespace(models=['m1'], models_note=5, usage_measures=[])


def test_a_non_str_models_note_fails_only_its_own_account(db):
    r = Rig(db)
    caller = _NoteBoom(HOME, harness_id='noteboom')
    r.do(calls.decide_provider_terms, who=r.user, harness_id=caller.id, headless='permitted')
    with db.read() as conn:
        _req, snap, _ = R.call_snapshot(
            conn, callers=[caller], feed=r.feed, preference=ports.OwnCallPreference(),
            purpose='brain', schema=None, project_id=None, min_tier=None)
    mine = [a for a in snap['accounts'] if a['harness'] == caller.id]
    assert mine and mine[0]['models'] == []
    assert mine[0]['models_note'].startswith('TypeError')


def test_an_adapter_error_is_shape_scrubbed_on_the_bound_homes_lane(monkeypatch):
    monkeypatch.setattr(R, 'scrub_text', lambda text, homes: text)
    out = R._adapter_error(ValueError('login under C:/Users/zed/x failed'), homes=object())
    assert 'C:/Users/zed' not in out
