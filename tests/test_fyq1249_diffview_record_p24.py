"""P24 fyq1249 (T-2579 F3, triage C-15 and C-16): diffview.record on a damaged or
briefly unreadable snapshot index.

C-15: a record refused for an unreadable index must still trim the versions it wrote.
C-16: a transient OSError on a jsonstore read of index.json sets the unreadable latch;
      a later record must write once the file reads again.
The stray .prev a refused record leaves is pinned as kept on purpose by T-3251
(tests/v1/unit/test_t9327_diffview_snapshot_index_a.py), so validate-first is an OWNER pin.
"""
import builtins
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest  # noqa: E402
from claude_sessions import diffview, events, jsonstore  # noqa: E402

INDEX = diffview._INDEX
KEEP = diffview.KEEP_VERSIONS


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, 'last_corruption', {})


def _snap_dir(proj):
    return os.path.join(str(proj), diffview._SNAP_SUBDIR)


def _prev_names(d, key):
    return sorted(n for n in os.listdir(d)
                  if n.startswith(key + '.') and n.endswith('.prev')
                  and n[len(key) + 1:-len('.prev')].isdigit())


def _damage_index(d):
    with open(os.path.join(d, INDEX), 'wb') as f:
        f.write(b'{"ts": 1,')


def test_a_refused_record_trims_the_versions_it_wrote(tmp_path):
    proj = str(tmp_path / 'proj')
    for i in range(KEEP):
        assert diffview.record(proj, None, 'k', f'v{i}', f'v{i + 1}') is True
    d = _snap_dir(proj)
    assert len(_prev_names(d, 'k')) == KEEP
    _damage_index(d)

    assert diffview.record(proj, None, 'k', 'x', 'y') is False

    assert len(_prev_names(d, 'k')) == KEEP


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: T-3251 pins the .prev a refused record writes as kept on purpose '
    '(test_t9327 asserts 2 files). Validate-first would leave 1. Owner decides which rule holds.'))
def test_a_refused_record_writes_no_new_prev(tmp_path):
    proj = str(tmp_path / 'proj')
    assert diffview.record(proj, None, 'k', 'v0', 'v1') is True
    d = _snap_dir(proj)
    _damage_index(d)

    assert diffview.record(proj, None, 'k', 'v1', 'v2') is False

    assert len(_prev_names(d, 'k')) == 1


def test_a_transient_read_failure_does_not_refuse_later_records(tmp_path, monkeypatch):
    proj = str(tmp_path / 'proj')
    assert diffview.record(proj, None, 'k', 'v0', 'v1') is True
    d = _snap_dir(proj)
    target = os.path.abspath(os.path.join(d, INDEX))

    real_open = builtins.open
    failed = []

    def flaky_open(path, *a, **kw):
        if not failed and os.path.abspath(str(path)) == target:
            failed.append(path)
            raise OSError(5, 'transient read failure', str(path))
        return real_open(path, *a, **kw)

    monkeypatch.setattr(jsonstore, 'open', flaky_open, raising=False)
    assert jsonstore.load(target, default=[], expect=list) == []
    assert target in jsonstore.unreadable

    assert diffview.record(proj, None, 'k', 'v1', 'v2') is True
    with real_open(target, encoding='utf-8') as f:
        assert len(json.load(f)) == 2
