"""One-shot: claudectl -> archeus across every tracked text file.

ONE string is still HELD BACK deliberately and restored after the substitution:

  claudectl.space              the domain is not bought yet; the site and the
                               docs still deploy there until it is.

`babarmuhammad/claudectl` was held here too until the GitHub repo was renamed.
It is released now. Nothing was broken by the rename — GitHub redirects the old
path, and that covers `raw.githubusercontent.com` too, so the README's
screenshots kept resolving (checked, not assumed). The links are updated anyway
for two reasons: an address should name the thing it points at rather than lean
on a shim, and that shim dies the moment anything else occupies the old path —
which only this account can do, but this account is exactly who would do it.

CHANGELOG.md is skipped entirely: its entries describe releases that really
were named claudectl.

Run from the repo root:  py tools/_rename_brand.py
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT_TIMEOUT_S = 60

#: Files that legitimately keep the old name, and are therefore never rewritten.
#:
#: `tests/test_no_old_brand_string.py` imports THIS set as its allowlist. They
#: were two lists for one concept exactly once, and the second run of this
#: script rewrote `migrate.py` to `OLD = 'archeus'` — a migration that finds
#: nothing, moves nothing, and still writes its done flag, which would have
#: stranded every existing user's settings and memory graph under the old name
#: permanently. Nothing failed; the tests were rewritten in the same pass, so
#: they went on passing. One list, or this happens again.
SKIP = {
    'CHANGELOG.md',                    # releases that really were named that
    '.gitignore',                      # keeps old machine-local state unstageable
    # the "Coming from claudectl" section — instructions that name the old
    # package because that is the thing being uninstalled. Verified to contain
    # no held string, so skipping the whole file cannot strand the domain.
    'docs/installation.md',
    # the design note that ARGUES for the rename: it has to write the old name to
    # explain what was wrong with it, and it quotes the substitution table by
    # name. Verified to contain no held string (the domain is referred to, never
    # spelled), so skipping the whole file cannot strand it.
    'notes/brand-study.md',
    # the handoff note for the harness work: it documents what the migration
    # repairs, and two of those things ARE the old name (a stale CLAUDECTL_* var,
    # a plugin still installed under the old id). Verified to contain no held
    # string — it names no domain — so skipping it cannot strand one.
    'notes/harness-integration-and-the-migration.md',
    'claude_sessions/migrate.py',      # the one module that must know both names
    # the history copy reads folders of the old program, whose settings file kept the old
    # name; no held string in any of the three
    'archeus/legacy/sources.py',
    'archeus/legacy/inventory.py',
    'tests/v1/legacy_home.py',
    # the final release under the old name: it ships no code, and its whole job
    # is to BE that name on PyPI and depend on this one. Both files deliberately
    # link to the repository rather than the documentation domain, so skipping
    # them cannot strand the one string still waiting on an external move.
    'packaging/legacy-name/pyproject.toml',
    'packaging/legacy-name/README.md',
    'tests/test_migration.py',
    # the migration's gap tests: they build old-name fixtures to prove they are moved
    'tests/test_gaps3_claude_sessions_migrate_a.py',
    'tests/test_gaps3_claude_sessions_migrate_b.py',
    'tests/test_gaps22_migrate_a.py',
    'tests/v1/unit/test_gaps27_cs_migrate_a.py',
    'tests/v1/unit/test_propsd623_migrate_loop_task_id.py',
    'tests/v1/unit/test_r52_hunt_g.py',      # builds an old-name migration target for the mutant harness
    'tests/test_fyq307_tools.py',            # builds old-name settings and token files for the e2e migration probe
    'tests/test_no_old_brand_string.py',
    'tools/_rename_brand.py',
    'tools/_mut_migration.py',
    'tools/_e2e_migration.py',
}

#: substring -> placeholder. Placeholders use a character that cannot occur in
#: source text, so restoring them cannot collide with anything real.
HOLD = {
    'claudectl.space': '\x00HOLD-DOMAIN\x00',
    # The README's one deliberate mention. It is HELD rather than the whole file
    # being SKIPped, because the same file carries a dozen repository URLs that
    # do have to change — and skipping it turned "Formerly claudectl" into
    # "Formerly archeus", which says nothing at all.
    'Formerly <code>claudectl</code>': '\x00HOLD-FORMERLY\x00',
    # The site FAQ answers the query that actually brings people here: the old
    # name outranks the new one and is the largest single source of impressions
    # this site has (position 7.6, measured). Same argument as the README line
    # above — `www/lib/faq.ts` is full of the current name and has to stay
    # renameable, so the three deliberate mentions are held rather than the file
    # skipped. Rewriting them would turn the answer into "archeus was renamed to
    # archeus", which answers nobody.
    'the same as claudectl': '\x00HOLD-FAQ-Q\x00',
    'claudectl was renamed to archeus': '\x00HOLD-FAQ-A\x00',
    'pip install -U claudectl': '\x00HOLD-FAQ-UPGRADE\x00',
    # Two real names in the V1 architecture, permanent like the README line: the
    # legacy settings file the P25.5 migration reads (`migrate.py` knows both
    # names), and the private growth repository, which is still called that.
    # Renaming either would point the documents at files that do not exist.
    'old `claudectl.json`': '\x00HOLD-LEGACY-SETTINGS\x00',
    '`claudectl-growth`': '\x00HOLD-GROWTH-REPO\x00',
}

SUBS = (('claudectl', 'archeus'),
        ('Claudectl', 'Archeus'),
        ('CLAUDECTL', 'ARCHEUS'))


def _leaves_root(rel):
    # islink() sees only the last component: a link or junction above it points outside
    full = os.path.join(ROOT, rel.replace('/', os.sep))
    root = os.path.normcase(os.path.realpath(ROOT)) + os.sep
    return os.path.islink(full) or not os.path.normcase(os.path.realpath(full)).startswith(root)


def tracked_text_files():
    try:
        out = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True,
                             check=True, timeout=GIT_TIMEOUT_S).stdout
    except subprocess.TimeoutExpired:
        raise SystemExit('git ls-files timed out; nothing was rewritten')
    try:
        names = out.decode('utf-8').split('\0')
    except UnicodeDecodeError:
        raise SystemExit('git ls-files lists a name that is not UTF-8; nothing was rewritten')
    for rel in filter(None, names):
        if rel in SKIP or rel.endswith(('.ico', '.png', '.gif', '.jpg', '.woff',
                                        '.woff2', '.ttf', '.zip', '.gz', '.pdf')):
            continue
        # a symlink's target is outside this file: never replace the link with a copy
        if _leaves_root(rel):
            print('  not rewritten, link or outside the repository: ' + rel)
            continue
        yield rel


def substitute(src):
    """The rename, with every HELD string parked behind its placeholder first
    and put back afterwards — so the substitution cannot see it."""
    txt = src
    for real, ph in HOLD.items():
        txt = txt.replace(real, ph)
    for old, new in SUBS:
        txt = txt.replace(old, new)
    for real, ph in HOLD.items():
        txt = txt.replace(ph, real)
    return txt


def _put(path, text):
    """Replace *path* through a temp file, keeping its mode: an interrupted rewrite
    leaves the tracked file whole, never truncated."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), suffix='.tmp')
    try:
        with io.open(fd, 'w', encoding='utf-8', newline='') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        shutil.copymode(path, tmp)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def main():
    changed = []
    unread = []
    for rel in tracked_text_files():
        path = os.path.join(ROOT, rel.replace('/', os.sep))
        try:
            # newline='' on BOTH read and write: read it and the string keeps
            # the file's real '\r\n', write it and they go back untouched.
            # Pairing a translating read with a non-translating write is what
            # silently converts a CRLF checkout to LF and churns the diff.
            with io.open(path, encoding='utf-8', newline='') as f:
                src = f.read()
        except (OSError, UnicodeDecodeError):
            unread.append(rel)
            continue
        if 'claudectl' not in src.lower():
            continue
        txt = substitute(src)
        if txt != src:
            _put(path, txt)
            changed.append(rel)
    print('%d files rewritten' % len(changed))
    for rel in changed:
        print('  ' + rel)
    for rel in unread:
        print('  NOT READ, not rewritten, may still name the old brand: ' + rel)
    return 1 if unread else 0


if __name__ == '__main__':
    sys.exit(main())
