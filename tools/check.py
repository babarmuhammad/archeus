"""The gate a change passes before it is merged: `py tools/check.py --base <commit>`.

Runs the fixed gates, then every test file that names a file changed since the base
(uncommitted and untracked files included), then the client's own tests when it changed.
`--part 1/3` runs a third of it: three runs, one per part, are the whole gate.
Exit 0: all passed. Exit 1: a check failed. Exit 2: a check could not run, which is no verdict.
"""

import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
#: run whatever changed: each has caught a regression the tests beside the change did not
GATES = ('tests/v1/contract', 'tests/v1/design', 'tests/v1/integration/test_db_schema.py',
         'tests/v1/unit/test_mutation_suites_parse.py', 'tests/v1/unit/test_planning_units.py',
         'tests/v1/unit/test_gaps_api_schemas.py',
         'tests/test_surface_parity.py', 'tests/v1/unit/test_repo_store.py',
         # these read the whole source tree, so they name no module a change could match
         'tests/v1/unit/test_guards.py', 'tests/v1/unit/test_p20_secrets.py',
         'tests/v1/unit/test_policy_boundaries.py',
         'tests/v1/unit/test_pv20_activate.py', 'tests/v1/unit/test_t144_log_guard.py',
         'tests/v1/unit/test_v2_pv3_modality_pin.py', 'tests/v1/unit/test_v2_seams_pin.py',
         'tests/test_encoding_and_atomicity.py', 'tests/test_persisted_scrub.py',
         'tests/test_no_shadowed_tests.py', 'tests/test_no_old_brand_string.py',
         'tests/v1/judge/test_traceability.py',
         # the judge reaches Core through a helper file, so no change selects these
         'tests/v1/judge/test_c03_session_handoff.py',
         'tests/v1/judge/test_h01_r01_session_harnesses.py')
#: too slow for a gate that runs after every card; CI runs it
SLOW = ('tests/v1/integration/test_verification.py',)
#: patterns of tests that fail on the base too; the reason stands beside each
KNOWN = ()
CHUNK = 40
CHUNK_TIMEOUT_S = 3600


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True,
                          encoding='utf-8', check=True).stdout.splitlines()


def changed(base):
    return sorted(set(git('diff', '--name-only', base))
                  | set(git('ls-files', '--others', '--exclude-standard')))


def names(file):
    """A pattern for a test that names *file* (a repo-relative path): a module the way it is
    imported or its quoted file name, any other file by its name."""
    if not file.endswith('.py'):
        return re.compile(r'(?<![\w.-])%s\b' % re.escape(file.split('/')[-1]))
    path = file[:-3].split('/')
    if path[-1] == '__init__':
        path.pop()
    stem = re.escape(path[-1])
    if len(path) == 1:
        return re.compile(r'\b%s\b' % stem)
    parent = re.escape(path[-2])
    return re.compile(r'\b%s[./\\]%s\b|from [\w.]*\b%s import [^\n]*(?:\([^)]*)?\b%s\b'
                      r'''|(?<=['"/\\])%s\.py(?=['"])'''
                      % (parent, stem, parent, stem, stem))


def tests_for(files, texts):
    """The test files to run for *files*: the changed tests, and those of *texts*
    (path -> source) that name a changed file."""
    pats = [names(f) for f in files if not f.startswith(('tests/', 'archeus/api/static/'))]
    own = {f for f in files if f in texts}
    return sorted(own | {p for p, t in texts.items() if any(r.search(t) for r in pats)})


def verdict(code, out):
    """(unexpected failures, whether the run gave a verdict) of one pytest run."""
    bad = [ln for ln in re.findall(r'^(?:FAILED|ERROR) (\S.*)', out, re.M)
           if not any(re.search(k, ln) for k in KNOWN)]
    return bad, code == 0 or (code == 1 and bool(re.search(r'^(?:FAILED|ERROR) ', out, re.M)))


def run(cmd, cwd=ROOT, timeout=CHUNK_TIMEOUT_S, env=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=timeout, env=env, shell=isinstance(cmd, str))
    except subprocess.TimeoutExpired:
        return None, 'no result after %d s' % timeout
    return r.returncode, r.stdout + r.stderr


def part(text):
    """(k, n) of `k/n`, 1 <= k <= n."""
    m = re.fullmatch(r'(\d+)/(\d+)', text)
    if not m or not 1 <= int(m[1]) <= int(m[2]):
        raise argparse.ArgumentTypeError('%r is not K/N with 1 <= K <= N' % text)
    return int(m[1]), int(m[2])


def without_early_stop(addopts):
    """PYTEST_ADDOPTS without the options that stop at the first failures: a run that
    stops at a known failure says nothing about the rest."""
    kept, words = [], iter(shlex.split(addopts))
    for w in words:
        if w == '--maxfail':
            next(words, None)
            continue
        if w.startswith('--maxfail=') or w in ('--exitfirst', '--sw', '--stepwise',
                                               '--sw-skip', '--stepwise-skip'):
            continue
        # -x alone or bundled with other switches; `-rxs` and `-kx` take a value
        flags = re.match(r'-([xvqsl]*)', w)
        if flags and 'x' in flags[1]:
            w = '-' + flags[1].replace('x', '') + w[flags.end():]
            if w == '-':
                continue
        kept.append(w)
    return shlex.join(kept)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--base', required=True, help='the commit the change starts from')
    ap.add_argument('--list', action='store_true', help='name what would run, and stop')
    ap.add_argument('--part', type=part, default=(1, 1), metavar='K/N',
                    help='only the K-th of N shares of the work, to run them side by side')
    a = ap.parse_args(argv)
    k, of = a.part
    sys.stdout.reconfigure(errors='replace')      # a redirected Windows console cannot print every sign
    try:
        files = changed(a.base)
    except (OSError, subprocess.CalledProcessError) as e:
        print('NO VERDICT git: %s' % (getattr(e, 'stderr', None) or e))
        return 2
    texts = {p.relative_to(ROOT).as_posix(): p.read_text('utf-8', 'replace')
             for p in (ROOT / 'tests').rglob('test_*.py')}
    near = [t for t in tests_for(files, texts)
            if t not in SLOW and not any(t == g or t.startswith(g + '/') for g in GATES)]
    print('%d changed files, %d gates, %d test files that name them'
          % (len(files), len(GATES), len(near)), flush=True)
    if a.list:
        print('\n'.join([*GATES, *near]))
        return 0
    failed, broken, ran = [], [], 0
    chunks = [list(GATES)] + [near[i:i + CHUNK] for i in range(0, len(near), CHUNK)]
    for n, chunk in enumerate(chunks):
        if n % of != k - 1:
            continue
        ran += 1
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
            # the default homes are the user's own data
            env = dict(os.environ, ARCHEUS_HOME=os.path.join(home, 'a'),
                       CLAUDE_CONFIG_DIR=os.path.join(home, 'c'), OMP_NUM_THREADS='2',
                       PYTEST_ADDOPTS=without_early_stop(os.environ.get('PYTEST_ADDOPTS', '')))
            os.makedirs(env['CLAUDE_CONFIG_DIR'])
            code, out = run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                             '--no-header', *chunk], env=env)
        bad, ok = verdict(code, out)
        failed += bad
        if not ok:
            broken.append('pytest group %d (exit %s): %s' % (n, code, out.strip()[-600:]))
        print('group %d of %d: %s' % (n + 1, len(chunks), (out.strip().splitlines() or [''])[-1]),
              flush=True)
        for f in bad:               # now, not an hour later with the verdict
            print('  FAILED', f, flush=True)
        if bad:                     # pytest cuts the reason off a long test name
            for line in re.findall(r'^E   .*', out, re.M)[:20]:
                print('   ', line[:300], flush=True)
    others = [('API docs', [sys.executable, 'tools/gen_api_docs.py', '--check'], ROOT),
              ('generated UI', [sys.executable, 'tools/gen_ui.py', '--check'], ROOT),
              ('ruff', [sys.executable, '-m', 'ruff', 'check', '.'], ROOT)]
    if any(f.startswith('clients/app/') for f in files):
        app = ROOT / 'clients' / 'app'
        others += [('client types', 'npm run typecheck', app), ('client tests', 'npm test', app)]
    for name, cmd, cwd in others if k == 1 else ():
        code, out = (run(cmd, cwd=cwd) if not isinstance(cmd, str) or shutil.which('npm')
                     else (None, 'npm is not installed'))
        if code is None or 'No module named ruff' in out:
            broken.append('%s: %s' % (name, out.strip()[-300:]))
        elif code:
            failed.append('%s: %s' % (name, out.strip()[-1500:]))
        print('%s: %s' % (name, 'ok' if code == 0 else 'NOT ok'), flush=True)
    for f in failed:
        print('FAILED', f)
    for b in broken:
        print('NO VERDICT', b)
    print('check.py%s: %s%s' % (
        ' part %d/%d' % a.part if of > 1 else '',
        'no verdict' if broken else 'failed' if failed else 'passed',
        '' if ran else ' (no test group fell to this part)'))
    return 2 if broken else 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
