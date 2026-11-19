"""T-2235 (Qwen review, round 52): probes for the findings that held against the code.

Strict xfails fail today for the reason in their marker. Fixed findings lose the
marker in their own commit; owner-question findings keep it (see the reasons)."""
import datetime as dt
import sqlite3

import pytest

from archeus.core import memory_export as M
from archeus.core import metrics, ports
from archeus.core.homes import Homes
from archeus.core.redact import redact
from archeus.harnesses.fake import FakeCaller
from archeus.infra.db import Database
from v1.unit.test_gaps_core_calls import _OK, _actors, _ask, _own

HOMES = Homes([], [], platform='win32')
PROJECT = {'id': 'pj_1', 'name': 'Demo'}


def _item(**kw):
    base = {'id': 'ki_x', 'type': 'FACT', 'state': 'CONFIRMED', 'title': 'T', 'text': '',
            'origin': 'explicit', 'observed_at': '2026-11-02T09:00:00.000Z',
            'supersedes_id': None, 'anchors': [], 'source_ref': None, 'purged': False}
    base.update(kw)
    return base


def _headings(text):
    return [line for line in text.splitlines() if line.startswith('## ')]


# F2: the sk- and AKIA token rules have no word-edge guard (the JWT rule does),
# so ordinary words that end in "sk-" lose their tail.
@pytest.mark.xfail(strict=True, reason="F2: the sk- rule matches inside a word and redacts it")
@pytest.mark.parametrize('text', ['risk-management plan', 'task-tracking',
                                  'disk-quota-exceeded', 'feature/task-scheduling'])
def test_F2_sk_rule_does_not_cut_a_word(text):
    assert redact(text) == text


@pytest.mark.xfail(strict=True, reason="F2: the AWS key rule matches inside a word")
def test_F2_aws_key_rule_does_not_cut_a_word():
    word = 'XA' + 'KIA' + 'ABCDEFGHIJKLMNOP'
    assert redact(word) == word


# F11 (owner question, pinned by test_a_value_starting_with_a_dash_is_left_to_the_pem_rule):
# a keyed bare value that starts with '-' walks past every keyed rule.
@pytest.mark.xfail(strict=True, reason="F11 owner question: a keyed value starting with '-' is not redacted")
def test_F11_dash_led_keyed_value_is_redacted():
    secret = '-' + 'P@ssw0rd'
    assert 'P@ssw0rd' not in redact('password: ' + secret)


# F12: anchors and knowledge text skip _line, so a newline in them opens a heading.
@pytest.mark.xfail(strict=True, reason="F12: an anchor with a newline opens a heading (anchors skip _line)")
def test_F12_newline_in_an_anchor_opens_no_heading():
    text = M.render(PROJECT, [_item(anchors=['a\n## FORGED'])], HOMES)
    assert _headings(text) == []


@pytest.mark.xfail(strict=True, reason="F12 owner question: knowledge text keeps its newlines, so a line can open a heading")
def test_F12_newline_in_knowledge_text_opens_no_heading():
    text = M.render(PROJECT, [_item(text='before\n## FORGED\n- id: x')], HOMES)
    assert _headings(text) == []


# F12 (second half): the call record keeps the OSError text, which names a path.
@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


@pytest.mark.xfail(strict=True, reason="F12: the workdir OSError goes into the call record without redact or home scrub")
def test_F12_workdir_error_keeps_the_home_path_out_of_the_call_record(db):
    caller = FakeCaller('pi', replies=_OK)

    def workdir(_rd):
        raise OSError('not a plain directory (a link, junction or file): '
                      'C:\\Users\\' + 'SYNTHUSER' + '\\.archeus\\run')
    got = _ask(_own(db, _actors(db)[0], [caller]), workdir=workdir)
    assert got.state == 'failed'
    assert 'SYNTHUSER' not in got.detail


# F8: export lets _write's OSError escape as a traceback; the other failures print and return.
@pytest.mark.xfail(strict=True, reason="F8: export raises OSError out of _write instead of printing and returning 1")
def test_F8_export_to_a_directory_prints_and_returns_one(tmp_path, monkeypatch, capsys):
    db_file = tmp_path / 'archeus.db'
    db_file.write_bytes(b'')
    out = tmp_path / 'out'
    out.mkdir()
    monkeypatch.setattr(M.connection, 'db_path', lambda: str(db_file))
    monkeypatch.setattr(M.connection, 'inspect', lambda path: sqlite3.connect(':memory:'))
    monkeypatch.setattr(M.rows, 'get', lambda conn, cls, key: object())
    monkeypatch.setattr(M.queries, 'view', lambda project: {})
    monkeypatch.setattr(M.queries, 'list_knowledge', lambda conn, key: [])
    monkeypatch.setattr(M.resources, 'homes', lambda conn, a, b: HOMES)
    monkeypatch.setattr(M, 'render', lambda project, items, homes: 'x\n')
    assert M.export('pj_1', str(out)) == 1
    assert capsys.readouterr().err


# F8 (owner question, pinned by test_a_failed_write_leaves_the_target_as_it_was): the temp file
# has a fixed name, so a user's file there is truncated, and the failure path deletes it.
@pytest.mark.xfail(strict=True, reason="F8 owner question: a foreign file at the fixed name memory.md.tmp is overwritten and removed")
def test_F8_a_foreign_file_at_the_tmp_name_survives_a_failed_write(tmp_path):
    target = tmp_path / 'memory.md'
    target.mkdir()
    tmp = tmp_path / 'memory.md.tmp'
    tmp.write_text('USER NOTES\n', encoding='utf-8')
    with pytest.raises(OSError):
        M._write(str(target), 'x\n')
    assert tmp.exists() and tmp.read_text(encoding='utf-8') == 'USER NOTES\n'


# F7 (owner question): the backlog is every finished day since the first event, not the
# MAX_DAYS window that Health can show.
@pytest.mark.xfail(strict=True, reason="F7 owner question: missing_days fills every day since the first event, past MAX_DAYS")
def test_F7_backlog_is_capped_at_max_days():
    conn = sqlite3.connect(':memory:')
    conn.execute('CREATE TABLE events (at TEXT)')
    conn.execute('CREATE TABLE metrics_daily (day TEXT)')
    conn.execute("INSERT INTO events VALUES ('2023-11-19T00:00:00.000Z')")
    assert len(metrics.missing_days(conn, dt.date(2026, 11, 19))) <= metrics.MAX_DAYS


# nit: LegacyOwnCallPreference strips a non-string model setting and raises AttributeError.
@pytest.mark.xfail(strict=True, reason="nit: a non-string headless_harness_model setting raises AttributeError in get()")
def test_non_string_model_settings_are_ignored(monkeypatch):
    import claude_sessions.config as cfg
    monkeypatch.setattr(cfg, 'load_settings',
                        lambda: {'headless_harness_model': 5, 'extract_model': 7})
    pref = ports.LegacyOwnCallPreference().get()
    assert pref.model is None and pref.claude_model is None
