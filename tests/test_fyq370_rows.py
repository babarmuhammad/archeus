"""Audit rows of triage-r55 (T-9072..9084) on timestamps and time grammar: 9077-4,
9077-5, 9077-7, 9077-8, 9077-9, 9078-2, 9078-3, 9080-5, 9080-9."""

import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from archeus.core.application import automations, executions, knowledge, resources
from archeus.core.application import authorization as A
from archeus.core.domain import ids, instants
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref


def test_plus_returns_utc_when_now_has_an_offset():
    assert A._plus('2026-01-01T10:00:00+08:00', timedelta(hours=1)) == '2026-01-01T03:00:00.000Z'


def test_due_compares_the_instant_not_the_text(monkeypatch):
    a = SimpleNamespace(id='a1', trigger={'kind': 'schedule'}, next_run_at='2026-01-01T01:00:00+08:00')
    monkeypatch.setattr(automations, 'enabled', lambda conn: [a])
    assert [x.id for x in automations.due(None, '2026-01-01T00:30:00Z')] == ['a1']


def test_now_iso_has_milliseconds_like_the_updated_at_producer():
    assert re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z', executions._now_iso())


class _Reached(Exception):
    pass


class _TxStop:
    def where(self, *args, **kwargs):
        raise _Reached


def _import(held_at):
    return knowledge.import_meeting(_TxStop(), actor=None, name='n', held_at=held_at,
                                    notes_sha256='0' * 64, notes_size=1, imported_from='x')


def test_held_at_reads_fractions_as_rfc3339_on_every_interpreter():
    with pytest.raises(_Reached):
        _import('2024-01-05T10:00:00.5Z')


@pytest.mark.parametrize('held_at', ['20240101', '2024-01-05T24:00:00Z'])
def test_held_at_refuses_basic_format_and_midnight_24(held_at):
    with pytest.raises(ValueError):
        _import(held_at)


def test_resources_epoch_reads_fractions_as_rfc3339():
    assert resources._epoch('2026-01-01T00:00:00.5Z') == \
        datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() + 0.5


def test_resources_epoch_refuses_text_that_is_not_an_instant():
    with pytest.raises(ValueError):
        resources._epoch('2024-01-05T24:00:00Z')


def test_observe_skips_a_feed_value_that_is_not_seconds(monkeypatch):
    monkeypatch.setattr(resources, 'latest_usage', lambda conn, account_id: None)
    readings = {'a1': {'observed_at': 1.7e12, 'windows': {'5h': 10}, 'source': 'feed'}}
    resources.observe(SimpleNamespace(conn=None), actor=None, readings=readings)


@pytest.mark.parametrize('text', ['2024-01-05T24:00:00Z', '20240105T100000Z', '2024-01-05T10:00:00,5Z'])
def test_instant_refuses_basic_format_comma_fraction_and_24_hour(text):
    assert instants.instant(text) is None


def test_instant_accepts_rfc3339_with_space_separator_and_fraction():
    assert instants.instant('2024-01-05 10:00:00.5Z') == datetime(2024, 1, 5, 10, 0, 0, 500000,
                                                                  tzinfo=timezone.utc)


def test_event_at_must_be_an_instant():
    actor = Ref('user_device', ids.new_id('principal'))
    ev = new_event('mission.updated', Ref('mission', ids.new_id('mission')), actor,
                   payload={}, workspace=ids.GLOBAL_WORKSPACE)
    with pytest.raises(ValueError, match='at is not an instant'):
        replace(ev, at='yesterday')


def test_label_names_a_cmd_shim_by_its_tool():
    a = SimpleNamespace(chip_host=None, argv=['C:\\Program Files\\nodejs\\npm.cmd', 'install'],
                        target='npm', action_class='run')
    assert executions._label(a) == 'npm install'
