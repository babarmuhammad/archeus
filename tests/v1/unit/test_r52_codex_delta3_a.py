"""R52 Codex delta3 findings: strict xfail probes, one per finding that holds in the code.

 1. canonical.canonicalise_hook  git clean -e/--exclude operands are read as deletion
                                 targets, so a DENY on .env stops matching
 2. memory.acquire_scan_lock     a claim whose JSON is not yet written (empty lock file,
                                 as the O_EXCL fallback leaves it) is read as stale and
                                 taken over. The interleaved race itself does not reproduce
                                 on Windows (an open handle blocks the reader's remove), so
                                 this probes the reader-side reclaim directly.

Each probe fails for the stated reason until its guard lands.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

import pytest                                      # noqa: E402

from archeus.core.execution import canonical as C  # noqa: E402
from archeus.core.policy import rules as R         # noqa: E402
from claude_sessions import memory                 # noqa: E402


@pytest.mark.xfail(strict=True, reason="git clean -e operands are read as deletion targets, "
                                       "so a DENY on .env does not match the clean")
@pytest.mark.parametrize('flag', ['-e ', '--exclude='])
def test_git_clean_exclude_operand_keeps_deny_on_env(tmp_path, flag):
    deny = R.rule(id='t', scope_level='GLOBAL', action_class='destructive', decision='DENY',
                  match={'path_glob': ['.env']})
    command = 'git clean -fdx ' + flag + 'keep'
    (acts, held), _ = C.canonicalise_hook('Bash', command,
                                          {'workdir': str(tmp_path), 'branch': None})
    assert held is False
    assert R.matches(deny, acts[0]), 'the deny on .env no longer matches %r: paths=%r' % (
        command, acts[0].paths)


@pytest.mark.xfail(strict=True, reason="an empty lock file from a claim still being written is "
                                       "read as stale and removed, so a second worker takes it")
@pytest.mark.parametrize('hardlinks', [True, False])
def test_empty_claim_in_progress_is_not_taken_over(monkeypatch, tmp_path, hardlinks):
    proj = str(tmp_path / 'proj')
    os.makedirs(os.path.join(proj, memory.MEM_SUBDIR))
    monkeypatch.setattr(memory, '_scan_lock_roots', set())
    monkeypatch.setattr(memory, '_scan_lock_root', None)
    monkeypatch.setattr(memory, '_scan_lock_owner', {})
    open(memory._scan_lock_path(proj), 'w').close()      # the O_EXCL claim, JSON not yet written
    if not hardlinks:
        def no_hardlinks(*a, **k):
            raise OSError('no hardlinks on this filesystem')
        monkeypatch.setattr(memory.os, 'link', no_hardlinks)
    got = memory.acquire_scan_lock(proj)
    memory.clear_scan_lock(proj)
    assert got is False, 'a second worker took over a claim still being written'
