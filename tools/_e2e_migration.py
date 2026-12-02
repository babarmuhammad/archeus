"""End-to-end migration check against a COPY of this machine's real profile.

The unit tests build a synthetic old layout; this one uses the real thing,
because the shapes that break a migration are the ones nobody thought to
invent — `claudectl-account-creds` was a directory none of the tests knew about
and is only handled because the migration matches a prefix rather than a list.

Nothing here touches anything live. `USERPROFILE` is redirected at a copy —
the same lever `config.py` reads at import — and the project-path resolver is
stubbed out, because the copied transcripts still name the real directories
they were recorded in. The old-config-dir list is stubbed to the copy too:
the copied settings still name the real account dirs, and a run would rename
them.

Only the settings file is copied. Every other `claudectl*` entry (credentials,
tokens, anything added later) is replaced by a stand-in with the same name.

Run:  py tools/_e2e_migration.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL = os.path.join(os.environ.get('USERPROFILE') or os.path.expanduser('~'),
                    '.claude')

#: the only claudectl* entry copied as it is; everything else is a stand-in
ALLOWED = {'claudectl.json'}
PLACEHOLDER = 'not the real thing'

PROBE = r'''
import json, os, sys
sys.path.insert(0, %r)
from claude_sessions import migrate, config as _c, paths

# The copied transcripts name the REAL working directories they were recorded
# in, so leaving the resolver live would migrate this machine's actual project
# folders — a check that edits what it is checking. Stubbed out: the real-path
# branch is what tests/test_migration.py covers, and what this run is for is
# the config-dir shapes nobody thought to invent.
paths.find_actual_path = lambda *a, **k: None
migrate._old_config_dirs = lambda: [os.path.dirname(_c.settings_file)]

before = bool(migrate.pending())
moved, failed = migrate.run()
after = bool(migrate.pending())
leftovers = sorted(n for n in os.listdir(os.path.dirname(_c.settings_file))
                   if n.startswith('claudectl'))
s = _c.load_settings()
print(json.dumps(dict(pending=before, moved=len(moved), failed=[str(f) for f in failed[:3]],
                      pending_after=after, leftovers=leftovers,
                      migrated_from=s.get('migrated_from'),
                      accounts=len(s.get('accounts') or []), theme=s.get('theme'))))
'''


def _stand_in(src, dst):
    if os.path.isdir(src):
        os.makedirs(dst)
        with io.open(os.path.join(dst, 'placeholder'), 'w') as f:
            f.write(PLACEHOLDER)
    else:
        with io.open(dst, 'w') as f:
            f.write(PLACEHOLDER)


def _verdict(stdout):
    lines = stdout.strip().splitlines()
    return json.loads(lines[-1]) if lines else None


def main():
    if not os.path.isdir(REAL):
        print('no real profile at %s — nothing to check' % REAL)
        return 1
    tmp = tempfile.mkdtemp(prefix='archeus-e2e-')
    home = os.path.join(tmp, '.claude')
    os.makedirs(home)
    copied = []
    try:
        for name in os.listdir(REAL):
            if not name.startswith('claudectl'):
                continue
            src = os.path.join(REAL, name)
            dst = os.path.join(home, name)
            if name in ALLOWED:
                shutil.copy2(src, dst)
            else:
                _stand_in(src, dst)
            copied.append(name)
        # two real project folders, transcripts and all
        pr_src, pr_dst = os.path.join(REAL, 'projects'), os.path.join(home, 'projects')
        os.makedirs(pr_dst, exist_ok=True)
        for enc in sorted(os.listdir(pr_src))[:2]:
            shutil.copytree(os.path.join(pr_src, enc), os.path.join(pr_dst, enc), symlinks=True)
            copied.append('projects/' + enc)
        print('copied %d entries into %s\n' % (len(copied), home))

        env = dict(os.environ, USERPROFILE=tmp, HOME=tmp)   # expanduser reads HOME off Windows
        env.pop('CLAUDE_CONFIG_DIR', None)   # the copy is the default account here
        try:
            r = subprocess.run([sys.executable, '-c', PROBE % ROOT],
                               capture_output=True, text=True, env=env, cwd=tmp,
                               timeout=120)
        except subprocess.TimeoutExpired as e:
            print('the probe did not finish in 120 s')
            partial = e.stderr or b''
            print((partial.decode('utf-8', 'replace') if isinstance(partial, bytes) else partial)[-2000:])
            return 1
        if r.returncode:
            print(r.stderr[-2000:])
            return 1
        v = _verdict(r.stdout)
        if v is None:
            print('no verdict from the probe:\n' + r.stdout)
            return 1
        print(json.dumps(v, indent=1))
        bad = []
        if v['leftovers']:
            bad.append('leftovers: %s' % v['leftovers'])
        if v['failed']:
            bad.append('failed: %s' % v['failed'])
        if v['pending'] and v['moved'] == 0:
            bad.append('pending, but nothing was moved: the check checked nothing')
        if v['pending_after']:
            bad.append('still pending after the run')
        if bad:
            print('\nFAILED:\n  ' + '\n  '.join(bad))
            return 1
        print('\nOK — nothing left under the old name, settings intact')
        return 0
    finally:
        shutil.rmtree(tmp)


if __name__ == '__main__':
    sys.exit(main())
