"""Mutation-verify the Phase 4 stage gates. Each mutation must turn the named
test red; a gate that survives its own mutation is testing the bug."""
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'claude_sessions', 'web', 'stage.js')
BAK = SRC + '.mutbak'
TESTS = os.path.join(ROOT, 'tests', 'test_stage.py')

MUTS = [
    ('new TH.IcosahedronGeometry(1, 1)', 'new TH.DodecahedronGeometry(1, 0)',
     'test_the_clusters_are_geodesic_cages_not_platonic_solids'),
    ('Math.pow(h, 4) * 1.50', 'Math.pow(h, 3) * 1.15',
     'test_the_clusters_vary_in_size_and_collide_by_mass'),
    ('u_calm + 0.18', 'u_calm + 0.34',
     'test_a_link_is_duller_than_a_strut_and_a_node_is_the_brightest_thing'),
    ('core * 0.75', 'core * 0.40',
     'test_the_nodes_are_white_cored_with_a_coloured_halo'),
    ('0.55 * n.r * Math.pow(hr, 0.45)', '0.55 * n.r * hr',
     'test_a_cluster_is_made_of_clusters'),
    ('vec3 a = u_np[int(li)], b = u_np[int(lo)];', 'vec3 a = u_np[int(li)], b = a;',
     'test_a_link_joins_two_nodes_and_never_crosses_a_hull'),
    ('col = mix(u_bg, col, vF);', 'col = col;',
     'test_depth_washes_toward_the_background_before_calm_not_instead_of_it'),
    ('const TONES = [0, 0.25, 0.25, 0.5, 0.5, 0.75, 0.95];',
     'const TONES = [0, 0.2, 0.4, 0.6, 0.8, 0.9, 1.0];',
     'test_gold_and_green_reach_the_constellation'),
    ('mix(hue5(vN.y), hue5(vN.y + 0.28), vJ * 0.45)', 'hue5(vN.y)',
     'test_a_cage_is_one_hue_but_not_only_one_hue'),
    ('const seen = new Set(), V = [];', 'const seen = new Map(), V = [];',
     'test_the_joints_are_deduplicated_to_the_distinct_hull_vertices'),
]


TIMEOUT_S = 900
NOT_RUN = -1


def stale(muts):
    """Anchors that are not exactly once in SRC, and test ids not defined in TESTS:
    found before any run, so a stale list stops here and nothing is mutated."""
    with open(SRC, encoding='utf-8') as f:
        src = f.read()
    with open(TESTS, encoding='utf-8') as f:
        tests = f.read()
    problems = [f'anchor x{src.count(old)} (want 1): {old[:60]}'
                for old, _new, _t in muts if src.count(old) != 1]
    problems += [f'test not defined: {t}' for _o, _n, t in muts
                 if not re.search(rf'^def {re.escape(t)}\(', tests, re.M)]
    return problems


def run(test):
    try:
        r = subprocess.run([sys.executable, '-m', 'pytest', '-q', '--no-header',
                            f'tests/test_stage.py::{test}'],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=TIMEOUT_S, cwd=ROOT)
    except subprocess.TimeoutExpired:
        return None
    if r.returncode == 1 and re.search(r'\d+ failed', r.stdout):
        return 1
    return 0 if r.returncode == 0 else NOT_RUN


def _dirty(path):
    r = subprocess.run(['git', '-C', ROOT, 'status', '--porcelain', '--', path], capture_output=True,
                       text=True, check=True)
    return r.stdout.strip()


def main():
    problems = stale(MUTS)
    if problems:
        print('the mutant list is stale; nothing was mutated:\n  ' + '\n  '.join(problems))
        return 1
    if os.path.exists(BAK):
        print('%s exists: a run was killed before its restore, and the mutant in %s is '
              'not the original; restore %s from git, delete %s, then run again'
              % (BAK, SRC, SRC, BAK))
        return 1
    dirty = _dirty(SRC)
    if dirty:
        print('%s has uncommitted changes (%s); restore it from git, then run again'
              % (SRC, dirty))
        return 1
    for test in dict.fromkeys(t for _old, _new, t in MUTS):
        if run(test) != 0:
            print(f'RED OR NOT RUN baseline  {test}: the unmutated source must pass first; '
                  f'nothing was mutated')
            return 1
    shutil.copy2(SRC, BAK)
    bad = []
    try:
        for old, new, test in MUTS:
            with open(BAK, encoding='utf-8') as f:
                src = f.read()
            assert old in src, f'mutation target gone: {old}'
            with open(SRC, 'w', encoding='utf-8') as f:
                f.write(src.replace(old, new))
            rc = run(test)
            if rc is None:
                bad.append(test + ' (timed out)')
                print(f'TIMEOUT  {test}  <- {old[:44]}')
                continue
            print(('RED  ' if rc == 1 else 'GREEN' if rc == 0 else 'NOT RUN') + f'  {test}  <- {old[:44]}')
            if rc != 1:
                bad.append(test)
    finally:
        shutil.copy2(BAK, SRC)
        os.remove(BAK)

    print()
    if bad:
        print('NOT A GATE:', *bad, sep='\n  ')
        return 1
    print(f'all {len(MUTS)} mutations caught')
    return 0


if __name__ == '__main__':
    sys.exit(main())
