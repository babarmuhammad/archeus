"""R52 probes for the world and knowledge slice: `archeus/core/world/drift.py` (the
pure evaluator and the constraint-set token), `archeus/core/world/inspection.py`
(manifest requirement lines, the models-added diff, the Cargo inline table) and
`archeus/core/knowledge/ingest.py` (the notes file's name and date). The worker loop,
the knowledge passes and the digest are covered line by line by the existing suites;
their probes need the full database rig and are left to the next slice. Pure
functions and tmp_path only: no process, no network, no sleep.
"""

import pytest

from archeus.core.knowledge import ingest
from archeus.core.world import drift, inspection


def _payload(files=(), edges=(), deps=(), truncated=False):
    return {'files': list(files), 'edges': [list(e) for e in edges],
            'dependencies': list(deps), 'truncated': truncated}


def _c(cid, kind=None, spec=None, version=1, statement='a rule'):
    con = None if kind is None else {'kind': kind, 'spec': spec}
    return {'id': cid, 'version': version, 'statement': statement, 'constraint': con}


def test_prose_constraint_is_unchecked_and_never_satisfied():
    (f,) = drift.evaluate(_payload(), [_c('c1')])
    assert (f['status'], f['reason']) == ('unchecked', 'prose: cannot check automatically')


def test_a_forbidden_import_matches_across_directories_and_lists_every_violation_once():
    spec = {'from': 'app/ui/*', 'to': 'app/db/*'}
    edges = [('app/ui/deep/a.py', 'app/db/b.py'), ('app/ui/c.py', 'app/core/d.py')]
    (f,) = drift.evaluate(_payload(edges=edges), [_c('c1', 'forbid_dependency', spec)])
    assert f['status'] == 'violated' and f['violation_count'] == 1
    assert f['violations'] == [['app/ui/deep/a.py', 'app/db/b.py']]


def test_a_truncated_graph_leaves_a_clean_edge_rule_unchecked_not_satisfied():
    spec = {'from': 'app/ui/*', 'to': 'app/db/*'}
    (f,) = drift.evaluate(_payload(edges=[('app/ui/a.py', 'app/core/b.py')], truncated=True),
                          [_c('c1', 'forbid_dependency', spec)])
    assert (f['status'], f['reason']) == ('unchecked', 'graph_truncated')


def test_a_layer_import_that_points_up_the_layers_is_violated():
    spec = {'layers': ['app/ui/*', 'app/core/*', 'app/db/*']}
    ok = drift.evaluate(_payload(edges=[('app/ui/a.py', 'app/db/b.py')]),
                        [_c('c1', 'require_layering', spec)])
    bad = drift.evaluate(_payload(edges=[('app/db/b.py', 'app/ui/a.py')]),
                         [_c('c1', 'require_layering', spec)])
    assert ok[0]['status'] == 'satisfied'
    assert bad[0]['status'] == 'violated'


def test_a_missing_module_is_violated_unless_the_graph_was_cut_short():
    spec = {'path': 'app/core/*.py'}
    missing = drift.evaluate(_payload(files=['app/ui/a.py']), [_c('c1', 'module_exists', spec)])
    cut = drift.evaluate(_payload(files=['app/ui/a.py'], truncated=True),
                         [_c('c1', 'module_exists', spec)])
    assert (missing[0]['status'], missing[0]['reason']) == (
        'violated', 'no file matches app/core/*.py')
    assert (cut[0]['status'], cut[0]['reason']) == ('unchecked', 'graph_truncated')


def test_a_framework_pin_is_read_through_name_case_and_a_release_of_the_major():
    spec = {'package': 'React', 'version': '19'}
    ok = drift.evaluate(_payload(deps=[{'name': 'react', 'spec': '^19.3.0'}]),
                        [_c('c1', 'framework_pinned', spec)])
    old = drift.evaluate(_payload(deps=[{'name': 'react', 'spec': '^18.2.0'}]),
                         [_c('c1', 'framework_pinned', spec)])
    absent = drift.evaluate(_payload(deps=[]), [_c('c1', 'framework_pinned', spec)])
    assert ok[0]['status'] == 'satisfied'
    assert (old[0]['status'], old[0]['reason']) == (
        'violated', "react is declared as '^18.2.0', not 19")
    assert absent[0]['reason'] == 'react is not a dependency'


def test_the_violation_list_is_capped_but_the_count_is_not():
    edges = [('app/ui/%02d.py' % i, 'app/db/x.py') for i in range(25)]
    (f,) = drift.evaluate(_payload(edges=edges),
                          [_c('c1', 'forbid_dependency', {'from': 'app/ui/*', 'to': 'app/db/*'})])
    assert f['violation_count'] == 25 and len(f['violations']) == drift.MAX_LISTED


def test_the_constraint_token_ignores_order_and_moves_when_a_version_moves():
    a, b = _c('a', version=1), _c('b', version=2)
    assert drift.token([a, b]) == drift.token([b, a])
    assert drift.token([a, b]) != drift.token([a, _c('b', version=3)])


def test_a_model_file_is_news_only_after_a_first_baseline():
    payload = {'files': ['app/models.py', 'db/models/user.py', 'schema.sql', 'app/x.py']}
    assert inspection.models_added(None, payload) == []
    previous = {'files': ['app/models.py']}
    assert inspection.models_added(previous, payload) == ['db/models/user.py', 'schema.sql']


@pytest.mark.parametrize('line,want', [
    ('requests[security] >= 2.0 ; python_version >= "3"', ('requests', '>= 2.0')),
    ('Flask_SQLAlchemy==3.0  # pinned here', ('flask-sqlalchemy', '==3.0')),
    ('-r base.txt', None),
    ('# just a comment', None),
    ('./local_package', None),
])
def test_a_requirement_line_yields_its_name_and_specifier_or_nothing(line, want):
    got = inspection._requirement(line, 'requirements.txt')
    assert (None if got is None else (got['name'], got['spec'])) == want


@pytest.mark.xfail(strict=True, reason='archeus/core/world/inspection.py:_dependencies, the '
                   'Cargo.toml inline table takes the first quoted string, which is the feature '
                   'name here, not the version')
def test_a_cargo_inline_table_reads_its_version_wherever_it_sits(tmp_path):
    (tmp_path / 'Cargo.toml').write_text(
        '[dependencies]\ntokio = { features = ["full"], version = "1.35" }\n', encoding='utf-8')
    (dep,) = inspection._dependencies(str(tmp_path), [])
    assert dep == {'name': 'tokio', 'spec': '1.35', 'manifest': 'Cargo.toml'}


def test_a_notes_file_takes_its_name_and_date_from_the_file_and_its_home_is_the_test_home(
        tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    p = tmp_path / 'Sprint review 2026-05-01.md'
    p.write_text('no heading here\n', encoding='utf-8')
    got = ingest.read_notes(str(p))
    assert got['name'] == 'Sprint review' and got['held_at'] == '2026-05-01'
    assert got['size'] == len(p.read_bytes()) and len(got['sha256']) == 64


def test_a_notes_file_with_an_impossible_date_and_no_undated_opt_in_is_refused(
        tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    p = tmp_path / 'review 2026-02-30.md'
    p.write_text('body\n', encoding='utf-8')
    with pytest.raises(ValueError):
        ingest.read_notes(str(p))
    got = ingest.read_notes(str(p), allow_undated=True)
    assert got['held_at'] is None
