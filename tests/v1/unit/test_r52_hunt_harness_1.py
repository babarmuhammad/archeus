"""Strict probes for the r52 defect hunt over the harness, node and export code.

Each probe is a strict xfail: it fails today for the reason in its name and flips
to a pass when the one-guard fix lands in its own commit.
"""

import json
import os

import pytest

from archeus.core import memory_export as M
from archeus.core.homes import Homes
from archeus.infra.paths import processes_registry
from archeus.node.local import LocalNode

HOMES = Homes([], [], platform='win32')
PROJECT = {'id': 'pj_1', 'name': 'Demo'}


def item(**kw):
    base = {'id': 'ki_x', 'type': 'FACT', 'state': 'CONFIRMED', 'title': 'T', 'text': '',
            'origin': 'inferred', 'observed_at': None, 'supersedes_id': None,
            'source_kind': None, 'source_ref': None, 'anchors': [], 'purged': False}
    return dict(base, **kw)


@pytest.mark.xfail(strict=True, reason='memory export scrubs only registered homes; an '
                   'unregistered C:\\Users\\<name> shape reaches the markdown file')
def test_an_unregistered_user_profile_path_is_scrubbed_from_the_export():
    profile = 'C:\\' + 'Users\\' + 'Ada'
    text = M.render(PROJECT, [item(title='Build', text='ran in ' + profile + '\\proj')], HOMES)
    assert 'Ada' not in text


@pytest.mark.xfail(strict=True, reason='process registry is read with strict UTF-8, so one '
                   'torn byte makes unended() raise and the e-stop without Core cannot kill')
def test_a_torn_utf8_byte_in_the_process_registry_keeps_the_other_lines(archeus_home):
    path = processes_registry()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    spawn = {'op': 'spawn', 'execution_id': 'ex_good', 'process_seq': 0, 'pid': 4321,
             'create_time': 1.0}
    with open(path, 'wb') as f:
        f.write(json.dumps(spawn, sort_keys=True).encode() + b'\n')
        f.write(b'{"op": "spawn", "note": "' + bytes([0xE2, 0x82]) + b'\n')
    assert [x['execution_id'] for x in LocalNode.unended()] == ['ex_good']
