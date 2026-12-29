"""`archeus memory export` (T-1072, export half): the pure renderer over fixture rows,
the redaction, a rerun that is byte-identical, one real database round trip and the
CLI's refusal when there is no database."""

from archeus.cli import main as cli
from archeus.core import memory_export as M
from archeus.core.application import knowledge as AK
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from archeus.infra.db import Database

HOMES = Homes([], [], platform='win32')


def item(**kw):
    base = {'id': 'ki_x', 'type': 'FACT', 'state': 'CONFIRMED', 'title': 'T', 'text': '',
            'origin': 'inferred', 'observed_at': None, 'supersedes_id': None,
            'source_kind': None, 'source_ref': None, 'anchors': [], 'purged': False}
    return dict(base, **kw)


PROJECT = {'id': 'pj_1', 'name': 'Demo'}
ITEMS = [
    item(id='ki_02', title='Core owns the database', text='Only Core writes it.',
         observed_at='2026-11-01T10:00:00.000Z',
         source_ref={'kind': 'repository_inspection', 'id': 'ri_01'}, anchors=['archeus/core']),
    item(id='ki_01', type='DECISION', title='  Ship   the export\nfirst ',
         text='Owner answer 124.', origin='explicit', observed_at='2026-11-02T09:00:00.000Z',
         supersedes_id='ki_00'),
    item(id='ki_03', type='DECISION', state='RETRACTED', title='Dropped'),
    item(id='ki_04', title='Purged', purged=True),
    item(id='ki_05', type='LESSON', state='CANDIDATE', title='Not yet'),
]

EXPECTED = """# Memory of Demo

Project `pj_1`. Confirmed knowledge only: 2 items.

## FACT

### Core owns the database

- id: ki_02
- origin: inferred
- observed: 2026-11-01T10:00:00.000Z
- source: repository_inspection ri_01
- anchors: archeus/core

Only Core writes it.

## DECISION

### Ship the export first

- id: ki_01
- origin: explicit
- observed: 2026-11-02T09:00:00.000Z
- supersedes: ki_00

Owner answer 124.
"""


def test_renders_confirmed_items_in_fixed_order_to_the_exact_string():
    assert M.render(PROJECT, ITEMS, HOMES) == EXPECTED


def test_rerun_over_the_same_rows_is_byte_identical():
    shuffled = list(reversed(ITEMS))
    assert M.render(PROJECT, ITEMS, HOMES).encode() == M.render(PROJECT, shuffled, HOMES).encode()


def test_a_secret_in_a_text_is_redacted():
    key = 'sk-' + 'x' * 24
    text = M.render(PROJECT, [item(id='ki_s', text='the key is ' + key)], HOMES)
    assert key not in text and '[redacted]' in text


def test_an_empty_project_says_so():
    assert M.render(PROJECT, [ITEMS[2]], HOMES) == (
        '# Memory of Demo\n\nProject `pj_1`. Confirmed knowledge only: 0 items.\n\n'
        '_No confirmed knowledge for this project yet._\n')


def test_export_round_trip_writes_the_same_bytes_twice(archeus_home, tmp_path):
    db = Database.open()
    actor = Ref('user_device', ids.new_id('principal'))

    def seed(tx, actor, pid):
        tx.insert(entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name='Demo'),
                  actor=actor)
        AK.new_item(tx, actor=actor, workspace_id=ids.GLOBAL_WORKSPACE, project_id=pid,
                    type='FACT', title='Core owns the database', text='Only Core writes it.',
                    state='CONFIRMED', origin='inferred', source_kind='inspection',
                    source_ref=Ref('repository_inspection', 'ri_01'), anchors=('archeus/core',))
    pid = ids.new_id('project')
    db.writer.execute(seed, {'actor': actor, 'pid': pid})
    db.close()
    out = tmp_path / 'memory.md'
    assert cli.main(['memory', 'export', '--project', pid, '--out', str(out)]) == 0
    first = out.read_bytes()
    assert cli.main(['memory', 'export', '--project', pid, '--out', str(out)]) == 0
    assert out.read_bytes() == first
    assert b'### Core owns the database' in first and b'\r' not in first


def test_no_database_means_no_file(archeus_home, tmp_path):
    out = tmp_path / 'memory.md'
    assert cli.main(['memory', 'export', '--project', 'pj_x', '--out', str(out)]) == 1
    assert not out.exists()
