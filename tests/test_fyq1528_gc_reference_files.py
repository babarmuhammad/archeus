"""fyq1528 — diskgc never moves a reference file aside, and an unreadable one blocks its account.

Thin slice over the real diskgc.run() (dry run and apply) on a temp account
directory. Reference files: projects/last-session.json and projects/<id>/tags.json.

 (a) a list-shaped tags.json stays in place across two apply runs and its
     tagged transcript survives both;
 (b) last-session.json = [1, {}] (no session id) skips the account: nothing is
     deleted and nothing is moved;
 (c) the run() report names the skipped account and the file that blocked it.
"""

import json
import os
import time

from claude_sessions import diskgc

DAY = 86400


def _old(path, days=400):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'x' * 10)
    t = time.time() - days * DAY
    os.utime(path, (t, t))
    return path


def _json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding='utf-8')
    return path


def _corrupt_copies(folder):
    return [n for n in os.listdir(folder) if '.corrupt-' in n]


def test_a_list_shaped_tags_json_stays_in_place_and_protects_its_transcript(tmp_path):
    acct = tmp_path / 'acct'
    proj = acct / 'projects' / 'D--x'
    tags = _json(proj / 'tags.json', ['bbbb'])
    tagged = _old(proj / 'bbbb.jsonl')
    diskgc.run(days=30, apply=False, cfgdir=str(acct))
    assert tags.is_file() and tagged.is_file()
    diskgc.run(days=30, apply=True, cfgdir=str(acct))
    diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert tags.is_file()
    assert tagged.is_file()
    assert _corrupt_copies(proj) == []


def test_last_session_with_no_session_id_skips_the_account(tmp_path):
    acct = tmp_path / 'acct'
    root = acct / 'projects'
    last = _json(root / 'last-session.json', [1, {}])
    transcript = _old(root / 'D--x' / 'cccc.jsonl')
    dry = diskgc.run(days=30, apply=False, cfgdir=str(acct))
    applied = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert dry['accounts'][0].get('skipped') and applied['accounts'][0].get('skipped')
    assert transcript.is_file()
    assert last.is_file()
    assert _corrupt_copies(root) == []


def test_the_report_names_the_skipped_account_and_its_blocking_file(tmp_path):
    acct = tmp_path / 'acct'
    proj = acct / 'projects' / 'D--x'
    tags = _json(proj / 'tags.json', ['bbbb'])
    _old(proj / 'bbbb.jsonl')
    r = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    (row,) = r['accounts']
    assert row['dir'] == str(acct)
    assert row.get('skipped')
    assert row.get('file') == str(tags)
    assert r['files'] == 0 and r['bytes'] == 0
