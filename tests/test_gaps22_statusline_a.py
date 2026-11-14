"""T-1703 gap probes for claude_sessions/statusline.py.

Covers branches no existing test pins: the age-string boundaries, a stamp that
is naive or in the future, a memory graph with no usable timestamp, cost and
width boundaries, wrong-shape and BOM-prefixed stdin, and a project directory
that does not exist. Every location is faked under tmp_path.
"""

import io
import json
import sys
from datetime import datetime, timedelta, timezone

import pytest

from claude_sessions import config as _c
from claude_sessions import statusline as sl


@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    cfg = home / '.claude'
    cfg.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(cfg))
    monkeypatch.setattr(_c, 'config_dir', str(cfg))
    monkeypatch.setattr(_c, 'projects_dir', str(cfg / 'projects'))
    monkeypatch.setattr(_c, 'settings_file', str(cfg / 'archeus.json'))
    monkeypatch.delenv('COLUMNS', raising=False)
    return home


@pytest.mark.parametrize('seconds, expected', [
    (0, 'now'),
    (89, 'now'),
    (90, '1m'),
    (5399, '89m'),
    (5400, '1h'),
    (172799, '47h'),
    (172800, '2d'),
])
def test_age_steps_at_each_boundary(seconds, expected):
    assert sl._age(seconds) == expected


def test_iso_age_reads_naive_stamps_as_utc_and_rejects_garbage():
    an_hour_ago = (datetime.now(timezone.utc) - timedelta(hours=1)).replace(tzinfo=None)
    naive = an_hour_ago.isoformat()
    assert abs(sl._iso_age(naive) - 3600) < 5
    assert sl._iso_age('not a date') is None
    assert sl._iso_age(12345) is None
    assert sl._iso_age('') is None
    assert sl._iso_age(None) is None


def test_a_future_stamp_reads_as_now_and_a_stampless_graph_says_no_memory_age():
    future = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    bit = sl._memory_bit({'entities': [{'type': 'module'}], 'generated_at': future})
    assert 'memory now' in bit

    no_stamp = {'entities': [{'type': 'module'}]}
    assert sl._memory_bit(no_stamp) == ''
    assert sl._memory_bit({'entities': [{'type': 'module'}],
                           'generated_at': 'yesterday-ish'}) == ''

    pending = {'entities': [{'type': 'lesson', 'status': 'pending'}]}
    assert sl._memory_bit(pending) == ''
    assert '1 to review' in sl._lessons_bit(pending)


@pytest.mark.parametrize('raw', ['[]', '"text"', '42', 'null', '[1, 2]', 'true'])
def test_wrong_shape_stdin_prints_a_blank_row_and_exits_zero(raw, monkeypatch, capsys):
    monkeypatch.setattr('sys.stdin', io.StringIO(raw))
    monkeypatch.setattr('sys.stdout', io.StringIO())
    assert sl.main([]) == 0
    out = sys.stdout.getvalue()
    assert out == '\n'
    assert capsys.readouterr().err == ''


def test_a_bom_prefixed_payload_degrades_to_a_blank_row_not_a_traceback(monkeypatch):
    payload = '﻿' + json.dumps({'model': {'display_name': 'Opus'}})
    monkeypatch.setattr('sys.stdin', io.StringIO(payload))
    monkeypatch.setattr('sys.stdout', io.StringIO())
    assert sl.main([]) == 0
    assert sys.stdout.getvalue() == '\n'


def test_cost_shows_only_a_positive_real_number_and_lines_only_when_nonzero():
    assert sl._cost_bit({'cost': {'total_cost_usd': 0}}) == ''
    assert sl._cost_bit({'cost': {'total_cost_usd': -1.5}}) == ''
    assert sl._cost_bit({'cost': {'total_cost_usd': True}}) == ''
    assert sl._cost_bit({'cost': {'total_cost_usd': '3.2'}}) == ''
    assert '$0.00' in sl._cost_bit({'cost': {'total_cost_usd': 0.004}})
    plain = sl._cost_bit({'cost': {'total_cost_usd': 1.0,
                                   'total_lines_added': 0,
                                   'total_lines_removed': 0}})
    assert '+' not in plain and '$1.00' in plain
    with_lines = sl._cost_bit({'cost': {'total_cost_usd': 1.0,
                                        'total_lines_added': 3,
                                        'total_lines_removed': 0}})
    assert '+3/-0' in with_lines


@pytest.mark.xfail(strict=True,
                   reason="statusline.py:374-375 tests line counts with isinstance(x, int), "
                          "which accepts bool, so {'total_lines_added': True} renders "
                          "'+True/-2'; every other numeric field in the module excludes bool")
def test_a_boolean_line_count_is_not_printed_as_a_number():
    bool_lines = sl._cost_bit({'cost': {'total_cost_usd': 1.0,
                                        'total_lines_added': True,
                                        'total_lines_removed': 2}})
    assert '+True' not in bool_lines
    assert '+' not in bool_lines


def test_columns_garbage_means_do_not_adapt_and_a_real_width_is_minus_two(monkeypatch):
    for bad in ('', 'abc', '-5', '1.5'):
        monkeypatch.setenv('COLUMNS', bad)
        assert sl._cols() == 0, bad
    monkeypatch.delenv('COLUMNS', raising=False)
    assert sl._cols() == 0
    monkeypatch.setenv('COLUMNS', '50')
    assert sl._cols() == 48


def test_a_project_directory_that_does_not_exist_gives_no_git_and_no_memory(
        fake_home, tmp_path, monkeypatch):
    gone = str(tmp_path / 'never-created')
    rows = sl.render_rows({'cwd': gone, 'model': {'display_name': 'Opus'}})
    assert any('Opus' in r for r in rows)
    assert any('no memory' in r for r in rows)
    assert not any('⑂' in r for r in rows)
    assert sl._git_bits(gone) == ('', '')
