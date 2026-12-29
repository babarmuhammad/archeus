"""fyq1664 (Codex delta63 F1, F2): a backslash in a policy glob is refused at write only, so a
stored rule still decodes and user_rules returns it; the Glob walk budget of a tick pass is
charged as entries are seen, failing walks included, and a spent pass starts no walk."""

import json
import os

import pytest

from archeus.core.application import authorization
from archeus.core.domain import entities, ids
from archeus.core.execution import canonical
from archeus.infra.db import rows


def _stored(match, retired_at=None):
    body = {'id': ids.new_id('policy_rule'), 'scope_level': 'USER', 'scope_ref': 'u1',
            'action_class': 'read', 'decision': 'ASK', 'locked': False, 'match': match,
            'boundary': None, 'outside': 'ASK', 'expires_at': None, 'source': 'user',
            'note': '', 'revision': 1, 'supersedes_rule_id': None, 'retired_at': retired_at}
    record = {m: None for m in rows.META}
    record.update(id=body['id'], body=json.dumps(body), retired_at=retired_at)
    return record


def test_a_stored_rule_with_a_backslash_glob_still_decodes_into_user_rules(monkeypatch):
    rec = _stored({'path_glob': 'src\\*.py'})
    monkeypatch.setattr(rows, '_select', lambda conn, cls, eq, after_rowid=None: [rec])
    assert authorization.user_rules(None)[0]['match'] == {'path_glob': 'src\\*.py'}


def test_a_retired_stored_rule_with_a_backslash_glob_still_decodes():
    rec = _stored({'path_glob': 'src\\*.py'}, retired_at='2026-12-01T00:00:00Z')
    assert rows.decode(entities.PolicyRule, rec).entity.retired_at


def test_oversized_glob_walks_in_one_pass_share_the_budget(tmp_path, monkeypatch):
    for i in range(60):
        (tmp_path / ('f%d.txt' % i)).write_text('x')
    monkeypatch.setattr(canonical, '_GLOB_CAP', 50)
    real_walk, scanned = os.walk, []

    def counting_walk(top, **kw):
        for dirpath, dirs, files in real_walk(top, **kw):
            scanned.append(len(dirs) + len(files))
            yield dirpath, dirs, files

    monkeypatch.setattr(canonical.os, 'walk', counting_walk)
    walk, outcomes = [100], []
    for _ in range(5):
        try:
            _, unclassified = canonical.canonicalise(
                'Glob', {'pattern': '*'}, {'workdir': str(tmp_path), 'walk': walk})
            outcomes.append('unclassified' if unclassified else 'ok')
        except canonical.WalkWaits:
            outcomes.append('waits')
    assert sum(scanned) <= 100 + 60
    assert outcomes[2:] == ['waits'] * 3


def test_a_walk_over_the_request_cap_is_still_unclassified(tmp_path, monkeypatch):
    monkeypatch.setattr(canonical, '_GLOB_CAP', 5)
    for i in range(10):
        (tmp_path / ('f%d.txt' % i)).write_text('x')
    _, unclassified = canonical.canonicalise('Glob', {'pattern': '*'},
                                             {'workdir': str(tmp_path), 'walk': [100]})
    assert unclassified
