"""fyq1741 (owner Q450): a range that cannot contain the constrained version is violated; one that
may, or that is not understood, stays unchecked."""

import pytest

from archeus.core.world import drift


def _status(version, *specs):
    payload = {'files': [], 'edges': [], 'truncated': False,
               'dependencies': [{'name': 'lib', 'spec': s, 'manifest': 'm%d' % i}
                                for i, s in enumerate(specs)]}
    c = {'id': 'c', 'version': 1, 'statement': 's',
         'constraint': {'kind': 'framework_pinned',
                        'spec': {'package': 'lib', 'version': version}}}
    return drift.evaluate(payload, [c])[0]['status']


@pytest.mark.parametrize('spec,version', [
    ('>=20', '19'), ('<2', '2'), ('<2.0', '2'), ('>=1,<2', '2'), ('>=1 <2', '2'),
    ('>= 3.0', '2'), ('1.x || 3.x', '2'), ('^1 || ^3', '2'), ('^1.2 || >=4', '2'),
    ('1.0.0 - 1.9.0', '2'), ('~1.4 || ~1.5', '1.6'), ('~=1.4.2', '1.5'),
    ('>=2.8,!=3.0', '2.7'), ('^0.2.3', '0.3'),
])
def test_a_range_that_cannot_contain_the_version_is_violated(spec, version):
    assert _status(version, spec) == 'violated'


@pytest.mark.parametrize('spec,version', [
    ('>=18', '19'), ('>2', '2'), ('<=2', '2'), ('!=2', '2'), ('^2.0.0', '2.7'),
    ('1.0.0 - 2.0.0', '2'), ('~=2.2', '2.7'), ('^0.2.3', '0.2.5'),
    # not understood completely
    ('>=1.0.0-beta', '3'), ('<2; python_version < "3"', '3'), ('^1 || latest', '3'),
    ('workspace:^1', '3'), ('>=1.*.3', '0'),
])
def test_a_range_that_may_contain_it_or_is_not_understood_is_unchecked(spec, version):
    assert _status(version, spec) == 'unchecked'


def test_several_manifests_are_violated_only_when_none_can_match():
    assert _status('19', '>=20', '^18.0.0') == 'violated'
    assert _status('19', '18.2.0', '>=18') == 'unchecked'
    assert _status('19', '>=20', '^19.1') == 'satisfied'
