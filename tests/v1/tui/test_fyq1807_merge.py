"""Inventory row 47: the terminal merges a worktree into the main one, after saying what it
will do."""
import sys

import pytest

from v1.integration.test_fyq1807_merge import make, tree_of, unhurried  # noqa: F401

from .conftest import app_on, core, plain, press  # noqa: F401

pytestmark = pytest.mark.skipif(sys.platform != 'win32',
                                reason='Core runs git in a project repository on Windows only')


def test_a_worktree_is_merged_from_its_row_after_a_confirmation(core, tmp_path):  # noqa: F811
    person, main, side, rid = make(core, tmp_path)
    (side / 'loose.txt').write_bytes(b'not added\n')
    pid = core.http('GET', '/v1/projects').json()['projects'][0]['id']
    app = app_on(core)
    app.go({'view': 'world', 'project': pid, 'trees': rid, 'tree': tree_of(core, rid)})
    plain(app)
    act = next(a for a in app._doc.acts if a['label'] == 'Merge into main')
    assert act['scope'] == 'admin'
    for said in ('branch side into main', '1 commit changing 2 files', 'left behind: 1 file',
                 'hooks do not run', 'Nothing is pushed'):
        assert said in act['confirm'], act['confirm']
    head = person.head(main)
    # another merge is another command: its key must not be the last one's
    assert head in act['ident'] and person.head(side) in act['ident'], act['ident']
    press(app, 'M')
    assert app.mode['kind'] == 'confirm'
    press(app, 'n')
    assert person.head(main) == head
    press(app, 'M', 'y')
    text = '\n'.join(x['text'] for x in (plain(app), app._doc.lines)[1])
    assert person.head(main) != head and (main / 'new.txt').exists()
    assert 'Merged side into main as commit ' + person.head(main)[:8] in ' '.join(text.split())
    assert 'Nothing to merge' in text
    assert not [a for a in app._doc.acts if a['label'] == 'Merge into main']


def test_coming_back_to_a_worktree_reads_its_merge_again(core, tmp_path):  # noqa: F811
    person, _main, side, rid = make(core, tmp_path)
    pid = core.http('GET', '/v1/projects').json()['projects'][0]['id']
    here = {'view': 'world', 'project': pid, 'trees': rid, 'tree': tree_of(core, rid)}
    app = app_on(core)
    app.go(dict(here))
    plain(app)
    (side / 'later.txt').write_bytes(b'later\n')
    person.git(side, 'add', 'later.txt')
    person.git(side, 'commit', '-qm', 'later')
    app.go({'view': 'world', 'project': pid})
    plain(app)
    app.go(dict(here))
    plain(app)
    act = next(a for a in app._doc.acts if a['label'] == 'Merge into main')
    assert '2 commits changing 3 files' in act['confirm'], act['confirm']
