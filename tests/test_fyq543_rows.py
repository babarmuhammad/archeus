"""fyq543 rows (triage-qwen-r60-c, T-2416..T-2427): confirmed defects in unowned files.

connections: a file whose realpath leaves the project is not indexed.
diskgc: a link whose target cannot be stat'ed (access denied) is not treated as dangling.
health: propose_allowlist writes the rules onto the settings file as it is at write time.
No model call, no network, no real archeus home.
"""

import json
import os

from claude_sessions import connections
from claude_sessions import diffview
from claude_sessions import diskgc
from claude_sessions import health


def test_walk_skips_file_symlink_pointing_outside_project(tmp_path, monkeypatch):
    # file symlinks need a privilege this machine's test account lacks, so the link is
    # a plain file whose realpath is faked to the outside target
    proj = tmp_path / 'proj'
    proj.mkdir()
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'secret.py').write_text('TOKEN = 1\n', encoding='utf-8')
    (proj / 'app.py').write_text('Y = 2\n', encoding='utf-8')
    (proj / 'link.py').write_text('', encoding='utf-8')
    link = os.path.normcase(os.path.join(os.path.abspath(str(proj)), 'link.py'))
    target = str(outside / 'secret.py')
    real_realpath = os.path.realpath
    monkeypatch.setattr(os.path, 'realpath', lambda p: target if os.path.normcase(
        os.path.abspath(p)) == link else real_realpath(p))
    files, _ = connections._walk_source_files(str(proj), 1000)
    names = [os.path.basename(f) for f in files]
    assert 'app.py' in names
    assert 'link.py' not in names


def test_dangling_keeps_link_whose_target_cannot_be_stat(tmp_path, monkeypatch):
    link = os.path.join(str(tmp_path), 'link')
    real_stat = os.stat

    def stat(p, *a, **k):
        if os.fspath(p) == link:
            raise PermissionError(13, 'denied')
        return real_stat(p, *a, **k)
    monkeypatch.setattr(os.path, 'islink', lambda p: os.fspath(p) == link)
    monkeypatch.setattr(os, 'stat', stat)
    assert diskgc._dangling(link) is False


def test_propose_allowlist_keeps_rule_added_while_diff_open(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    sp = proj / '.claude' / 'settings.json'
    sp.write_text(json.dumps({'permissions': {'allow': ['Bash(ls:*)']}}), encoding='utf-8')
    monkeypatch.setattr(health, 'frequent_bash_commands', lambda pf, **k: [('mytool', 3)])

    def confirm(old, new, title):
        d = json.loads(sp.read_text(encoding='utf-8'))
        d['permissions']['allow'].append('Bash(deny-me:*)')
        sp.write_text(json.dumps(d), encoding='utf-8')
        return True
    monkeypatch.setattr(diffview, 'confirm', confirm)
    n, _err = health.propose_allowlist(str(proj), 'pf')
    allow = json.loads(sp.read_text(encoding='utf-8'))['permissions']['allow']
    assert n == 1
    assert 'Bash(deny-me:*)' in allow and 'Bash(mytool:*)' in allow
