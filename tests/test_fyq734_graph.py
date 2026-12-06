"""fyq734 (T-9417): the graph payload cache holds no artifact store, and the
per-directory file counts take one pass over the files, not a scan per node."""

import gc
import weakref

from archeus.core.application import graph


class Store:
    def __init__(self, raw):
        self.raw = raw

    def __call__(self, sha):
        return self.raw


class CountingPath(str):
    calls = 0

    def startswith(self, *a):
        CountingPath.calls += 1
        return str.startswith(self, *a)


def test_the_payload_cache_does_not_keep_the_artifact_store_alive():
    store = Store(b'{"files": ["a.py"], "edges": []}')
    ref = weakref.ref(store)
    graph._payload('sha-fyq734', store)
    del store
    gc.collect()
    assert ref() is None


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
