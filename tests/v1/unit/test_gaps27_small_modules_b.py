"""T-2146 (P20 probe, card r47): small modules with no dedicated gaps probe.

Probes, with file:line in the source. Status is `xfail: defect open` (strict xfail,
asserted line fails in source) or `pass` (correct edge, pinned).

- archeus/core/knowledge/ingest.py:21,50 — xfail: defect open. `_DATE` uses `\\d`, which
  matches Unicode digits; a date in fullwidth digits in a file name is returned as
  held_at with non-ASCII digits instead of ISO YYYY-MM-DD (or as undated).
- archeus/core/knowledge/ingest.py:35 — xfail: defect open. The first `# ` heading is
  taken raw; ESC and NUL control characters in it reach the meeting name stored in
  the row (house rule: control characters must not reach stored rows).
- claude_sessions/statusline.py:642-643 — xfail: defect open. A UTF-8 BOM on stdin
  makes json.loads fail, so a valid payload is replaced by {} and dropped. Reached
  from the entry point claude_sessions/statusline_cli.py:33.
- archeus/infra/eventlog/retention.py:28,32-35 — pass. A NaN keep_days is refused with
  ValueError before any DELETE; the log is untouched.
- archeus/infra/eventlog/retention.py:32-35 — pass. An infinite keep_days hits the
  OverflowError branch and keeps the whole log (the negative window is already pinned
  at test_gaps_infra_eventlog_retention.py:423).
- claude_sessions/statusline_cli.py:31-35 — pass. Any exception from the renderer ends
  in exit 0 so the prompt is never broken (designed silent path, pinned).

Covered elsewhere, no probe added here (checked by Grep before writing):
- archeus/api/presence.py — tests/v1/unit/test_gaps27_api_auth_origin_a.py:307+
  (revoked wins, connections, recent window, fake clock).
- archeus/cli/tui/tokens.py — tests/v1/unit/test_gaps_cli_tui_tables.py (COLOURS checked
  against clients/app/tokens source).
- archeus/node/pv20_switches.py — tests/v1/unit/test_gaps27_node_mxc_pins_schema_a.py:204-243
  (bool-only, all-open/all-closed, unknown switch name, subclass refused).
- archeus/infra/eventlog/consumers.py — test_gaps_infra_eventlog_consumers.py and
  test_gaps3_infra_eventlog_consumers.py (Hold, crash between effect and cursor, MAX
  advance, duplicate effects, page limit).
- statusline stdin payload shapes and control characters — test_gaps27_cs_statusline_a.py
  and tests/test_statusline.py.

Isolation: in-process only. The retention rig uses Database.open() under the test
ARCHEUS_HOME from tests/v1/conftest.py, as the sibling retention test does. The ingest
artifact store and the statusline renderer are faked by monkeypatch. No subprocess,
no network, no real home or account directory.
"""

import io
import json
import re
import runpy
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from archeus.core.domain import ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.knowledge import ingest
from archeus.infra.db import Database
from archeus.infra.eventlog import retention
from claude_sessions import statusline as sl

ROOT = Path(__file__).resolve().parents[3]
NOW = datetime(2035, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
ACTOR = Ref('user_device', ids.new_id('principal'))
ESC = chr(27)
NUL = chr(0)


class _Artifacts:
    def put(self, data):
        return 'sha-%d' % len(data)


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(ingest, 'artifacts', _Artifacts())


def _write(path, data):
    path.write_bytes(data)
    return str(path)


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


def _z(dt):
    return dt.isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def _seed(db):
    """One event 400 days old (past any 180-day window) and one at NOW."""
    def stamp(tx, **_):
        for at in (_z(NOW - timedelta(days=400)), _z(NOW)):
            tx.append(new_event('mission.created', Ref('mission', ids.new_id('mission')),
                                ACTOR, at=at))
    db.writer.execute(stamp, {})


def _count(db):
    with db.read() as conn:
        return conn.execute('SELECT COUNT(*) FROM events').fetchone()[0]


# ── ingest.py: the date and the name of an untrusted notes file ──

@pytest.mark.xfail(strict=True, reason='archeus/core/knowledge/ingest.py:50 — _DATE (line 21) '
                   'matches Unicode digits, so a fullwidth-digit date is stored as held_at '
                   'with non-ASCII digits, not ISO YYYY-MM-DD')
def test_a_date_in_fullwidth_digits_is_stored_as_ascii_iso_or_not_at_all(store, tmp_path):
    fullwidth = '２０２６-０５-０４'     # 2026-05-04
    p = _write(tmp_path / ('sync-%s.md' % fullwidth), b'notes\n')
    held = ingest.read_notes(p, allow_undated=True)['held_at']
    assert held is None or re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', held)


@pytest.mark.xfail(strict=True, reason='archeus/core/knowledge/ingest.py:35 — the heading is '
                   'taken raw, so ESC and NUL control characters reach the meeting name '
                   'stored in the row')
def test_control_characters_are_not_kept_in_the_meeting_name(store, tmp_path):
    body = ('# Sync' + ESC + '[2Jx' + NUL + 'y\n').encode('utf-8')
    p = _write(tmp_path / 'sync-2026-05-04.md', body)
    name = ingest.read_notes(p)['name']
    assert not any(ord(c) < 32 or ord(c) == 127 for c in name)


# ── statusline stdin: a BOM-prefixed payload is read, not dropped ──

@pytest.mark.xfail(strict=True, reason='claude_sessions/statusline.py:643 — a UTF-8 BOM on '
                   'stdin makes json.loads fail, so the payload becomes {} and the valid '
                   'model field is lost')
def test_a_bom_prefixed_payload_is_read_not_discarded(monkeypatch):
    seen = []
    monkeypatch.setattr(sl, 'render', lambda data: seen.append(data) or '')
    payload = json.dumps({'model': {'display_name': 'Opus'}}).encode('utf-8')
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(b'\xef\xbb\xbf' + payload),
                                                       encoding='utf-8'))
    assert sl.main([]) == 0
    assert seen == [{'model': {'display_name': 'Opus'}}]


def test_the_statusline_entry_exits_zero_when_the_renderer_raises(monkeypatch):
    """statusline_cli.py:31-35 — any exception from main ends in exit 0, so Claude Code
    keeps the prompt. This is the designed silent path; pinned so it is not made loud."""
    def boom(_argv):
        raise RuntimeError('renderer fault')
    monkeypatch.setattr(sl, 'main', boom)
    monkeypatch.setattr(sys, 'path', list(sys.path))
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(ROOT / 'claude_sessions' / 'statusline_cli.py'), run_name='__main__')
    assert exc.value.code == 0


# ── retention: a window that is not a finite number of days ──

def test_a_nan_window_is_refused_and_removes_nothing(db):
    """retention.py:28 — `NaN < 0` is False, so NaN reaches the cutoff arithmetic at :32,
    where timedelta refuses it with ValueError before any DELETE runs."""
    _seed(db)
    with pytest.raises(ValueError):
        db.writer.execute(retention.prune, {'now': _z(NOW), 'keep_days': float('nan')})
    assert _count(db) == 2


def test_an_infinite_window_keeps_the_whole_log(db):
    """retention.py:32-35 — timedelta(days=inf) raises OverflowError, which the module maps
    to "keep everything". The event 400 days old must survive a window of infinity."""
    _seed(db)
    got = db.writer.execute(retention.prune, {'now': _z(NOW), 'keep_days': float('inf')})
    assert got == {'events': 0, 'through': 0, 'idempotency_keys': 0}
    assert _count(db) == 2
