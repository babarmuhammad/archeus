"""Compile the semantic memory graph into path-scoped Claude Code rules.

Each repo/module unit becomes <project>/.claude/rules/archeus-mem-*.md with a
`globs:` frontmatter — Claude Code loads the rule ONLY when it touches matching
files. Zero always-on token cost; per-module detail appears exactly when
relevant. Prunes only its own (prefix-scoped) files — user rules are never
touched.
"""

import hashlib
import json
import os
import re

from archeus.core.redact import redact

from .memory import tokens_estimate

RULE_PREFIX = 'archeus-mem-'
RULE_MARK = 'archeus memory: '
RULE_MAX_TOKENS = 400
RULE_STEM_MAX = 60
RULE_SUMMARY_MAX = 200


def _one_line(s):
    return ' '.join(str(s or '').split())


def _sanitize(s):
    return re.sub(r'[^A-Za-z0-9_-]+', '_', str(s or '')).strip('_') or 'root'


def _digest(repo, module):
    return hashlib.sha256(json.dumps([repo, module]).encode('utf-8')).hexdigest()[:12]


def _escapes(p):
    return ('..' in p.replace('\\', '/').split('/') or p[:1] in ('/', '\\')
            or bool(re.match(r'[A-Za-z]:', p)))


def rule_filename(repo, module, max_stem=RULE_STEM_MAX):
    stem = f"{RULE_PREFIX}{_sanitize(repo)}-{_sanitize(module)}"
    if len(stem) > max_stem:
        stem = f"{stem[:max_stem]}.{_digest(repo, module)}"
    return stem + '.md'


def _stem_cap(rules_dir):
    # Windows MAX_PATH is 260 including the directory. A truncated stem also gains a
    # 13-char digest suffix, and a collision gains another, so the stem leaves 229
    # characters beyond the directory. POSIX has no such limit.
    if os.name != 'nt':
        return RULE_STEM_MAX
    return max(16, min(RULE_STEM_MAX, 229 - len(rules_dir)))


def _unit_glob(entities, module=''):
    """Project-relative glob for a unit, derived from its entities' files.

    The common prefix is taken over PATH SEGMENTS, not characters.
    `os.path.commonprefix` is a string operation, so `{tests/, tools/}` produced
    the prefix `"t"` and the glob `"t/**"` — which matches nothing, so that
    rule's ~375 tokens could never load. And any unit whose files diverged at
    the first segment collapsed to `"**"`, i.e. ALWAYS loaded, in a module whose
    whole purpose is path-scoped laziness. Both were on disk in this repo.

    `module` is the fallback scope: it is the unit's own directory, which is a
    better answer than "everything" when the entities' files disagree.
    """
    dirs = set()
    for e in entities:
        for f in e.get('source_files', []) or []:
            if not str(f).strip() or _escapes(str(f)):
                continue
            # A file at the repo ROOT has an empty dirname, and dropping it
            # meant the prefix was computed from the unit's *other* files: the
            # `(root)` unit here holds README.md plus claude_sessions/__init__.py
            # and came out scoped `claude_sessions/**` — firing on a tree it is
            # not about and never on the root files it IS about. Kept as a
            # first-level entry so the common prefix correctly collapses.
            dirs.add(os.path.dirname(str(f).replace('\\', '/')).strip('/'))
    common = []
    if dirs and '' not in dirs:
        parts = [d.split('/') for d in dirs]
        for seg in zip(*parts):
            if len(set(seg)) != 1:
                break
            common.append(seg[0])
    mod = str(module or '').replace('\\', '/').strip('/')
    scoped_mod = mod and mod not in ('(root)', '.') and not _escapes(mod)
    if common:
        prefix = '/'.join(common)
        # The prefix must never be NARROWER than the unit it describes. The
        # entities' `source_files` are a representative SAMPLE (MODULE_MAX_FILES
        # caps it), so a unit whose sample happened to sit in one subdirectory
        # scoped itself to that subdirectory: `Claude/plugin/skills` — a rule
        # about all eight skills — came out `plugin/skills/changelog/**` and
        # would fire for one of them. Harmless while every rule loaded
        # unconditionally; load-bearing the moment `paths:` actually scopes.
        if scoped_mod and prefix.startswith(mod + '/'):
            return f"{mod}/**"
        return prefix + '/**'
    if scoped_mod:
        return f"{mod}/**"
    # A unit that genuinely spans the repo root gets a glob that still SCOPES —
    # '**' is indistinguishable from an always-on rule and defeats the point.
    return '*'


def render_rule(repo, module, summary, entities, relations):
    glob = _unit_glob(entities, module)
    # `paths:`, NOT `globs:`. Claude Code scopes a rule file on `paths:` alone —
    # "rules without a paths field are loaded unconditionally and apply to all
    # files" — and `globs:` is the Cursor spelling, which it does not recognise.
    # Every rule file this wrote was therefore loaded into EVERY session, ~3.9k
    # tokens on this repo, while archeus's own audit reported them as lazy.
    # Verified empirically: all 11 files appeared in a fresh session's context
    # with no matching file opened. Documented list form, one pattern per item.
    heading = _one_line(summary)[:RULE_SUMMARY_MAX]
    lines = [
        '---',
        'description: ' + json.dumps(RULE_MARK + f'{repo}/{module}'),
        'paths:',
        '  - ' + json.dumps(glob),
        '---',
        f"# {_one_line(repo)}/{_one_line(module)}" + (f" — {heading}" if heading else ''),
    ]
    for e in entities:
        s = _one_line(e.get('summary'))
        lines.append(f"- {_one_line(e.get('name'))} ({_one_line(e.get('type'))})" + (f" — {s}" if s else ''))
    names = {e.get('name') for e in entities}
    rels = [f"{_one_line(r['source'])} {_one_line(r.get('rel', 'relates'))} {_one_line(r['target'])}"
            for r in relations if r.get('source') in names and r.get('target') in names]
    if rels:
        lines.append("Relations: " + '; '.join(rels))
    text = '\n'.join(lines)
    while tokens_estimate(text) > RULE_MAX_TOKENS and len(lines) > 6:
        lines.pop(-2 if rels else -1)
        text = '\n'.join(lines)
    # the rule files sit in the project tree, where they can be committed
    return redact(text) + '\n'


def _owned(path):
    try:
        with open(path, encoding='utf-8-sig', errors='ignore') as f:
            return f.readline() == '---\n' and f.readline().startswith(
                'description: ' + json.dumps(RULE_MARK)[:-1])
    except OSError:
        return False


def _prune_owned(rules_dir):
    try:
        names = os.listdir(rules_dir)
    except OSError:
        return
    for nm in names:
        p = os.path.join(rules_dir, nm)
        if nm.startswith(RULE_PREFIX) and _owned(p):
            try:
                os.remove(p)
            except OSError:
                pass


def sync_rules(project_path, proj_folder, mem):
    """Write one rule per unit with >=2 entities; prune stale archeus-mem-*
    files. Returns list of written filenames. Best-effort."""
    from .config import load_settings
    rules_dir = os.path.join(project_path, '.claude', 'rules')
    on = load_settings().get('memory_rules', True)
    if on is not True:
        if on is False:     # only a real "off" deletes; a hand-edited 1 or "true" just writes nothing
            _prune_owned(rules_dir)
        return []
    by_unit = {}
    for e in mem.get('entities') or []:
        if not isinstance(e, dict) or e.get('type') == 'lesson' or not e.get('valid', True) \
                or not isinstance(e.get('name'), str) \
                or not isinstance(e.get('repo', ''), str) or not isinstance(e.get('module', ''), str):
            continue
        by_unit.setdefault((e.get('repo', ''), e.get('module', '')), {}).setdefault(e.get('name'), e)

    from . import config as _c
    written = []
    failed = False
    try:
        os.makedirs(rules_dir, exist_ok=True)
        if any(len(named) >= 2 for named in by_unit.values()) \
                and not _c.seed_dir_ignore(rules_dir, [RULE_PREFIX + '*']):
            _c.exclude_from_git(project_path, ['.claude/rules/%s*.md' % RULE_PREFIX], wild_name=True)
        keep = set()
        taken = set()
        cap = _stem_cap(rules_dir)
        for (repo, module), named in by_unit.items():
            ents = list(named.values())
            if len(ents) < 2:
                continue
            name = rule_filename(repo, module, cap)
            if name.casefold() in taken:
                name = name[:-3] + '.' + _digest(repo, module) + '.md'
            taken.add(name.casefold())
            keep.add(os.path.normcase(name))
            try:
                summary = (mem.get('summaries') or {}).get(f"{repo}/{module}", '')
                body = render_rule(repo, module, summary, ents, mem.get('relations') or [])
                p = os.path.join(rules_dir, name)
                if os.path.isfile(p) and not _owned(p):   # a file the user wrote under our name stays (Q95)
                    continue
                old = ''
                if os.path.isfile(p):
                    try:
                        old = open(p, encoding='utf-8', errors='ignore').read()
                    except Exception:
                        old = ''
                if old != body and not _c.write_atomic(p, body):
                    raise OSError('memrules: atomic rule write failed')
                written.append(name)
            except Exception:
                failed = True
                _c.log.exception('memrules: sync failed')
        # prune ONLY our own stale files, and only when every write landed
        if not failed:
            for nm in os.listdir(rules_dir):
                p = os.path.join(rules_dir, nm)
                if nm.startswith(RULE_PREFIX) and os.path.normcase(nm) not in keep and _owned(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass
    except Exception:
        _c.log.exception('memrules: sync failed')
    return written
