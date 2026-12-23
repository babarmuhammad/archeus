import json
import os
import sys

import pytest

from archeus.core.world import inspection
from claude_sessions import hooks

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import check  # noqa: E402

SHA = '0123456789abcdef0123456789abcdef01234567'


def test_a_guard_with_its_own_pattern_is_one_archeus_wrote():
    cmd = hooks._guard('command', 'npm publish', 'not from here')
    assert cmd not in hooks._WRITTEN
    assert hooks._archeus_wrote({'command': cmd}) is True


def test_a_users_command_that_only_contains_a_guard_stays_the_users():
    cmd = hooks._guard('command', 'npm publish', 'not from here')
    for theirs in ('mine.sh && ' + cmd, cmd + ' ; mine.sh', 'echo guard_hook.py'):
        assert hooks._archeus_wrote({'command': theirs}) is False


@pytest.mark.parametrize('name', ['HEAD', 'packed-refs'])
def test_a_git_file_over_the_cap_is_not_read_whole(name, tmp_path, monkeypatch):
    gd = tmp_path / '.git'
    (gd / 'refs' / 'heads').mkdir(parents=True)
    (gd / 'HEAD').write_text('ref: refs/heads/main', encoding='utf-8')
    (gd / name).write_text(('ref: refs/heads/main' if name == 'HEAD' else SHA + ' refs/heads/main\n')
                           + '\n' * 200, encoding='utf-8')
    monkeypatch.setattr(inspection, 'MANIFEST_MAX_BYTES', 100)
    asked = []
    monkeypatch.setattr(inspection.repos, '_git', lambda args, *a, **k: asked.append(args) or SHA)
    assert inspection.head_revision(str(tmp_path)) == SHA
    assert asked == [['rev-parse', 'HEAD']]     # git answers instead


def test_a_manifest_that_links_out_of_the_repository_is_not_read(tmp_path, monkeypatch):
    root, outside = tmp_path / 'repo', tmp_path / 'outside.json'
    root.mkdir()
    outside.write_text(json.dumps({'dependencies': {'x': '1'}, 'scripts': {'test': 'x'}}), encoding='utf-8')
    link = root / 'package.json'
    try:
        os.symlink(outside, link)
    except OSError:         # Windows without developer mode
        link.write_text(outside.read_text(encoding='utf-8'), encoding='utf-8')
        real = os.path.realpath
        monkeypatch.setattr(inspection.os.path, 'realpath',
                            lambda p, **k: str(outside) if str(p) == str(link) else real(p, **k))
    notes = []
    assert inspection._dependencies(str(root), notes) == []
    assert 'leaves the repository' in notes[0]
    assert inspection._commands(str(root), []) == ([], [])


def test_a_gate_part_without_a_test_group_says_so(monkeypatch, capsys):
    monkeypatch.setattr(check, 'changed', lambda base: [])
    monkeypatch.setattr(check, 'run', lambda cmd, **kw: (0, 'ok'))
    assert check.main(['--base', 'x', '--part', '2/2']) == 0
    assert 'part 2/2: passed (no test group fell to this part)' in capsys.readouterr().out
