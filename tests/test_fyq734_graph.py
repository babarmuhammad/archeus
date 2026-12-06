"""fyq734 (T-9417): the per-directory file counts take one pass over the
files, not a scan per node."""

from archeus.core.application import graph


class CountingPath(str):
    calls = 0

    def startswith(self, *a):
        CountingPath.calls += 1
        return str.startswith(self, *a)


def test_directory_counts_take_one_pass_over_the_files():
    files = [CountingPath('d%03d/f.py' % i) for i in range(300)]
    CountingPath.calls = 0
    out = graph._tree({'files': files, 'edges': []}, '', 1, 1000)
    assert CountingPath.calls < 10 * len(files)
    counts = {n['id']: n['counts']['files'] for n in out['nodes'] if 'counts' in n}
    assert counts == {'d%03d' % i: 1 for i in range(300)}


def test_directory_counts_match_a_plain_prefix_count_on_odd_paths():
    files = ['a//b/c.py', 'a/x.py', 'a//d.py', 'z/y/x.py', 'z.py', 'a/b/c/d.py']
    out = graph._tree({'files': files, 'edges': []}, '', 3, 1000)
    dirs = [n for n in out['nodes'] if 'counts' in n]
    assert dirs
    for n in dirs:
        assert n['counts']['files'] == sum(1 for f in files if f.startswith(n['id'] + '/')), n
