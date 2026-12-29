"""fyq866 OWNER pins: behaviour the Qwen review asks for, each needs an owner decision first.

Strict xfail: the test fails today; when the owner decides and the fix lands, the xfail
turns into a failure and the marker is removed. No existing pin is changed.
"""
import os

import pytest

from archeus.core import redact as _redact_mod
from archeus.core.policy import rules as R
from claude_sessions import health

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.xfail(strict=True, reason='OWNER: _clean strips "/." before the Windows segment fold, so '
                   '"a/. ./b" cleans to "a/./b"; test_fyq426_rows.py pins "a/./b". Recommendation: '
                   're-run the "/." strip after the nt fold and update that pin.')
def test_owner_windows_clean_gives_one_spelling_for_a_dot_segment(monkeypatch):
    monkeypatch.setattr(R.os, 'name', 'nt')
    assert R._clean('a/. ./b') == 'a/b'


@pytest.mark.xfail(strict=True, reason='OWNER: the exec-first-word block list lacks the GTFOBins-style '
                   'primitives. Recommendation: one data-driven block list covering awk, find, sed, tar, git, '
                   'and the JVM and Rust build tools.')
@pytest.mark.parametrize('word', ['awk', 'find', 'sed', 'tar', 'git', 'javac'])
def test_owner_exec_primitives_are_never_proposed(word):
    assert health._EXEC_FIRST_WORD.fullmatch(word), word


@pytest.mark.xfail(strict=True, reason='OWNER: only the first word of a Bash command is checked, so a wrapper '
                   'such as timeout or nohup is proposed and runs its argument. Recommendation: check every '
                   'token against the exec set, or the first non-flag token plus the wrappers.')
@pytest.mark.parametrize('word', ['timeout', 'nohup', 'watch', 'script'])
def test_owner_exec_wrappers_are_never_proposed(word):
    assert health._EXEC_FIRST_WORD.fullmatch(word), word


@pytest.mark.xfail(strict=True, reason='OWNER: redact masks a keyed-looking path segment such as '
                   '"token:v2", so distinct paths can collapse in the worklog. Recommendation: keep path '
                   'identity (store the raw name for dedup) and restrict masking to whole secret-shaped segments.')
def test_owner_redact_keeps_an_ordinary_path_with_a_colon_segment():
    assert _redact_mod.redact('notes/token:v2/handler.py') == 'notes/token:v2/handler.py'


@pytest.mark.xfail(strict=True, reason='OWNER: the usage refresh lock has no staleness bound, so a hung pass '
                   'disables refresh for the process life. Recommendation: a pass budget after which the '
                   'lock is retaken.')
def test_owner_usage_refresh_lock_has_a_staleness_budget():
    from claude_sessions import gui_api
    assert hasattr(gui_api, 'USAGE_REFRESH_BUDGET_S')


@pytest.mark.xfail(strict=True, reason='OWNER: mutate_p11._journal writes the journal in place, so a kill '
                   'mid-dump leaves a corrupt journal that bricks _recover. Recommendation: write through a '
                   'temp file and os.replace, and quarantine an unparseable journal in _recover.')
def test_owner_mutation_journal_is_written_atomically():
    with open(os.path.join(ROOT, 'tools', 'mutate_p11.py'), encoding='utf-8') as f:
        src = f.read()
    journal = src[src.index('def _journal'):src.index('def _recover') if 'def _recover' in src else None]
    assert 'os.replace' in journal
