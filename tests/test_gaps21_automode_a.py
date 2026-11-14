"""T-1678: claude_sessions/automode.py gap probes.

Five probes for branches no test pinned: a successful CLI run that prints plain
text rather than JSON, a failed run with no output at all, stderr winning over
stdout on failure, the defaultMode reader refusing non-string and non-object
shapes, and a denial with no tool or reason recorded and grouped as unknown.

Already pinned elsewhere and not repeated: tests/test_automode.py and
tests/test_gaps6_claude_sessions_automode_a.py / _b.py (sentinel handling and
dedup, clearing, non-dict autoMode, save failure, argv and timeout, the
400-character failure cut, denial log append, rotation, redaction, grouping).
"""

import copy
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from harness import Sandbox
from claude_sessions import automode, hooks, proc


@pytest.fixture
def settings(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    store = {}
    monkeypatch.setattr(hooks, '_load',
                        lambda cfgdir=None: copy.deepcopy(store.get(cfgdir, {})))
    monkeypatch.setattr(hooks, '_save',
                        lambda d, cfgdir=None: store.__setitem__(cfgdir, copy.deepcopy(d)) or True)
    return SimpleNamespace(store=store)


@pytest.fixture
def reply(monkeypatch):
    box = {'value': SimpleNamespace(returncode=0, stdout='', stderr='')}
    monkeypatch.setattr(automode, '_claude', lambda: '/fake/claude')
    monkeypatch.setattr(proc, 'run', lambda args, env=None, timeout=None, **k: box['value'])
    return box


def test_a_reset_that_prints_a_summary_is_a_success_with_its_text(reply):
    reply['value'] = SimpleNamespace(returncode=0, stdout='Reset 2 rules.\n', stderr='')
    assert automode.reset('acct') == (True, 'Reset 2 rules.')


def test_a_failure_with_no_output_names_the_subcommand(reply):
    reply['value'] = SimpleNamespace(returncode=3, stdout='', stderr='')
    assert automode.config_json('acct') == (False, 'auto-mode config failed')


def test_stderr_outranks_stdout_on_failure(reply):
    reply['value'] = SimpleNamespace(returncode=1, stdout='{"x": 1}', stderr='boom')
    assert automode.defaults_json('acct') == (False, 'boom')


def test_default_mode_reads_only_a_string_under_permissions(settings):
    settings.store['acct'] = {'permissions': {'defaultMode': 5}}
    assert automode.default_mode('acct') == ''
    settings.store['acct'] = {'permissions': {'defaultMode': 'acceptEdits'}}
    assert automode.default_mode('acct') == 'acceptEdits'


@pytest.mark.xfail(strict=True, reason=(
    'automode.py:138 default_mode calls .get on the permissions value without a '
    'mapping check; a hand-edited settings.json with a list there raises '
    'AttributeError instead of the documented empty string'))
def test_a_permissions_block_of_the_wrong_shape_reads_as_no_default(settings):
    settings.store['acct'] = {'permissions': ['acceptEdits']}
    assert automode.default_mode('acct') == ''


def test_a_denial_with_no_tool_or_reason_is_blank_and_grouped_as_unknown(tmp_path, monkeypatch):
    Sandbox(monkeypatch, tmp_path)
    project = str(tmp_path / 'proj')
    os.makedirs(project)
    assert automode.record(project, None, None, None) is True
    got = automode.summarise(project)
    assert [(g['key'], g['tool'], g['count'], g['reason'], g['samples']) for g in got] == \
        [('?', '?', 1, '', [])]
