"""Triage r53 T-9004 F5 and F7: a summed usage figure never reaches inf, and a database the
doctor cannot even open is a finding, not a traceback."""

import math
import os
import sqlite3

from archeus.core import calls as OC
from archeus.core import doctor as doc
from archeus.core.execution import manager
from archeus.infra.db import connection

from .test_gaps27_core_homes_doctor_export_a import good_hook, make_db


def test_two_finite_figures_that_sum_past_the_float_range_are_dropped():
    out = OC._add({'tokens_in': 1e308, 'tokens_out': 2}, {'tokens_in': 1e308, 'tokens_out': 3},
                  first=False)
    assert out == {'tokens_out': 5}
    assert all(math.isfinite(v) for v in out.values())


def test_a_database_that_cannot_be_opened_is_bit_one_not_a_crash(
        archeus_home, tmp_path, monkeypatch, capsys):
    make_db(archeus_home)

    def refuse(path):
        raise sqlite3.OperationalError('unable to open database file')

    monkeypatch.setattr(connection, 'inspect', refuse)
    monkeypatch.setattr(manager, 'HOOK', str(good_hook(tmp_path)))
    assert doc.doctor() == doc.DOCTOR_DB
    assert 'cannot be read' in capsys.readouterr().out
