"""fyq694 F1: the dangling-.gitignore branch never writes through a planted temp name.

The marker temp used the fixed name `.gitignore.<pid>.tmp` and open(..., 'w'), which
follows a link or a hard link already sitting there and truncates its target. A
dangling link needs symlink privilege, which this host lacks, so the link state is
simulated by patching os.path for the .gitignore path only; the planted temp is a
real hard link (no privilege needed on NTFS).
"""
import os
from unittest import mock

from claude_sessions import config


def test_a_planted_marker_temp_does_not_truncate_its_target(tmp_path):
    work = tmp_path / 'proj' / '.archeus'
    work.mkdir(parents=True)
    ign = os.path.join(str(work), '.gitignore')
    (work / '.gitignore').write_text('stale', encoding='utf-8')
    victim = tmp_path / 'victim.txt'
    victim.write_text('KEEP ME', encoding='utf-8')
    os.link(victim, '%s.%d.tmp' % (ign, os.getpid()))

    real_islink, real_exists = os.path.islink, os.path.exists

    def islink(p):
        return True if p == ign else real_islink(p)

    def exists(p):
        return False if p == ign else real_exists(p)

    with mock.patch.object(os.path, 'islink', islink), mock.patch.object(os.path, 'exists', exists):
        config._ensure_dir(str(work))

    assert victim.read_text(encoding='utf-8') == 'KEEP ME'
    assert 'Never commit it.' in (work / '.gitignore').read_text(encoding='utf-8')
