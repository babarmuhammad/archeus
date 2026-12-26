"""Code review — review the working diff (or a branch) against the project's
CLAUDE.md rules and learned memory lessons, and report confidence-scored
findings.

Inspired by the anthropics/claude-code `code-review` plugin: confidence
scoring (0-100), a high-confidence threshold to kill false positives, and
CLAUDE.md-compliance focus. Runs a single headless `claude -p` call via
memory._claude_stdin — defaults to a strong model (review_model → exec_model),
not the economy model, because review quality matters.
"""

import json
import os
import re
import subprocess
import sys

from . import memory
from . import render
from . import config as _c

SEV_ORDER = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
SEV_COLOR = {'critical': _c.C_ERR, 'high': _c.C_ERR,
             'medium': _c.C_WARN, 'low': _c.C_DIM}
MAX_DIFF_CHARS = 60000
CUT_NOTE = ('[The diff was cut: only the first %d bytes are shown, the rest was not '
            'reviewed.]' % MAX_DIFF_CHARS)


# ── git ──────────────────────────────────────────────────────

def _git(cwd, args, timeout=15):
    """Arguments the other way round from `repos._git`, and '' rather than
    None on failure — every caller here `.strip()`s the result directly."""
    from . import proc
    return proc.git(args, cwd, timeout) or ''


def _diff(project_path, args):
    """git diff text capped at MAX_DIFF_CHARS bytes and ending in CUT_NOTE when
    there was more, or None when git failed or timed out: a failed run must not
    read as an empty diff. The reviewed repo's
    own config must not run programs, so textconv and external diff are off."""
    from . import proc
    d = proc.git(['diff', '--no-ext-diff', '--no-textconv', *args[1:]], project_path,
                 max_bytes=MAX_DIFF_CHARS)
    if getattr(d, 'cut', False):
        return d + '\n' + CUT_NOTE
    return d


def get_diff(project_path, staged=False, base=None):
    """The changes to review. base → `git diff base...HEAD`; staged → index vs
    HEAD; default → working tree vs HEAD (staged + unstaged). Truncated. None when
    git failed or timed out, or when base is refused."""
    if base:
        if base.startswith('-'):            # `--output=<path>` would make git write a file
            return None
        return _diff(project_path, ['diff', f'{base}...HEAD'])
    if staged:
        return _diff(project_path, ['diff', '--staged'])
    from . import proc
    if proc.git(['rev-parse', '--verify', 'HEAD'], project_path) is None:
        # no HEAD commit: HEAD names an unborn branch (orphan), or the repo has no refs at
        # all; a failed git call on a repo that has commits is not unborn
        ref = (proc.git(['symbolic-ref', '-q', 'HEAD'], project_path) or '').strip()
        unborn = bool(ref) and proc.git(['for-each-ref', '--count=1', ref], project_path) == ''
        if not unborn and proc.git(['for-each-ref', '--count=1', 'refs/heads'], project_path) != '':
            return None
        # no commits yet → all changes, staged too: git diff against the empty tree
        # (mktree with no input prints its hash, sha1 or sha256 by repo format)
        empty = (proc.git(['mktree'], project_path) or '').strip()
        return _diff(project_path, ['diff', empty]) if empty else None
    return _diff(project_path, ['diff', 'HEAD'])


# ── guidance (CLAUDE.md rules + learned lessons) ─────────────

def gather_guidance(project_path, proj_folder=None):
    parts = []
    cmd = os.path.join(project_path, 'CLAUDE.md')
    if os.path.isfile(cmd):
        try:
            with open(cmd, encoding='utf-8', errors='ignore') as f:
                txt = f.read()
            parts.append("# PROJECT RULES (from CLAUDE.md — enforce these)\n"
                         + txt[:8000])
        except Exception:
            pass
    try:
        mem = memory.load_memory(project_path, proj_folder)
        lessons = [e for e in mem.get('entities', [])
                   if e.get('type') == 'lesson'
                   and e.get('status') in ('approved', 'pinned')]
        if lessons:
            parts.append("# LEARNED LESSONS (project conventions)\n" + '\n'.join(
                f"- {e.get('name', '')}: {e.get('summary', '')}"
                for e in lessons[:20]))
    except Exception:
        pass
    return '\n\n'.join(parts)


# ── prompt + parse ───────────────────────────────────────────

def build_prompt(diff, guidance):
    return (
        "You are a meticulous senior code reviewer. Review the git diff below.\n\n"
        + (guidance + "\n\n" if guidance else "")
        + "DIFF:\n" + diff + "\n\n"
        "Report ONLY issues you are genuinely confident are real problems in the "
        "CHANGED (added/modified) lines: bugs, correctness errors, security "
        "vulnerabilities, and violations of the project rules above. Do NOT report "
        "style nits, pre-existing issues outside this diff, or speculative "
        "concerns. Distinguish rule-violations from bugs via the category.\n\n"
        'Output ONLY JSON: {"findings":[...]}. Each element:\n'
        '{"file":"<path>","line":<int>,"severity":"critical|high|medium|low",'
        '"category":"bug|security|rule-violation|correctness|other",'
        '"confidence":<0-100 integer>,"summary":"<one line>",'
        '"detail":"<why it is wrong and how to fix it>"}\n'
        'If there are no real issues, output exactly {"findings":[]}.'
    )


#: enforced by --json-schema. An OBJECT wrapper rather than a bare array
#: because parse_findings already accepts both and the wrapper leaves room to
#: add fields later without changing the top-level type.
FINDINGS_SCHEMA = {
    'type': 'object',
    'properties': {'findings': {'type': 'array', 'items': {
        'type': 'object',
        'properties': {
            'file': {'type': 'string'},
            'line': {'type': 'integer'},
            'severity': {'type': 'string',
                         'enum': ['critical', 'high', 'medium', 'low']},
            'category': {'type': 'string',
                         'enum': ['bug', 'security', 'rule-violation',
                                  'correctness', 'other']},
            'confidence': {'type': 'integer'},
            'summary': {'type': 'string'},
            'detail': {'type': 'string'},
        },
        'required': ['file', 'severity', 'confidence', 'summary']}}},
    'required': ['findings'],
}


def parse_findings(text):
    """Extract a JSON array of findings from model output. Tolerates code
    fences and a {"findings":[...]} wrapper. Returns a list (possibly empty)."""
    if not text:
        return []
    t = text.strip()
    m = re.search(r'```(?:json)?\s*(.*?)```', t, re.S)
    if m:
        t = m.group(1).strip()
    # prefer the first [...] block; fall back to a {...} wrapper
    data = None
    if '[' in t and ']' in t:
        try:
            data = json.loads(t[t.index('['):t.rindex(']') + 1])
        except Exception:
            data = None
    if data is None and '{' in t:
        obj = memory._parse_json(t)
        if isinstance(obj, dict):
            data = obj.get('findings') or obj.get('issues')
    if not isinstance(data, list):
        return []
    return [f for f in data if isinstance(f, dict)]


def _conf(f):
    try:
        return int(f.get('confidence', 0) or 0)
    except (TypeError, ValueError, OverflowError):  # the prose fallback is not schema-checked
        return None


def _sev_key(f):
    return (SEV_ORDER.get(str(f.get('severity', '')).lower(), 4), -_conf(f))


# ── run ──────────────────────────────────────────────────────

def run_review(project_path, proj_folder=None, staged=False, base=None,
               min_confidence=None, model=None, silent=False):
    """Return {'findings': [...], 'empty': bool, 'raw_count': int, 'min': int}.
    'empty' means there was no diff to review."""
    from .config import load_settings
    s = load_settings()
    if min_confidence is None:
        try:
            min_confidence = int(s.get('review_min_confidence', 80) or 0)
        except Exception:
            min_confidence = 80
    model = model or s.get('review_model') or s.get('exec_model') or ''

    diff = get_diff(project_path, staged=staged, base=base)
    if diff is None:
        return {'findings': [], 'empty': False, 'failed': True, 'raw_count': 0,
                'min': min_confidence}
    if not diff.strip():
        return {'findings': [], 'empty': True, 'raw_count': 0, 'min': min_confidence}

    guidance = gather_guidance(project_path, proj_folder)
    prompt = build_prompt(diff, guidance)
    was = getattr(memory._tls, 'silent', False)
    memory._tls.silent = silent or was
    try:
        out = memory._claude_json(prompt, project_path, FINDINGS_SCHEMA,
                                  timeout=300, crumbs=('ARCHEUS', 'REVIEW'),
                                  label='Reviewing changes with Claude...',
                                  model=model)
    finally:
        memory._tls.silent = was
    # _claude_json already returns the parsed object (and falls back to the
    # prose recovery itself); parse_findings only has to normalise the shape
    answer = out.get('findings') if isinstance(out, dict) else out
    raw = [f for f in answer if isinstance(f, dict)] if isinstance(answer, list) else []
    if not raw and answer != []:        # no answer, or one of another shape: not "no issues"
        return {'findings': [], 'empty': False, 'failed': True, 'raw_count': 0,
                'min': min_confidence}
    kept = [f for f in raw if _conf(f) is not None and _conf(f) >= min_confidence]
    kept.sort(key=_sev_key)
    return {'findings': kept, 'empty': False, 'raw_count': len(raw),
            'min': min_confidence, 'cut': diff.endswith(CUT_NOTE)}


# ── render ───────────────────────────────────────────────────

def render_lines(result):
    """Colored text lines summarizing a review result (for pager / CLI)."""
    if result.get('cut'):
        return [f"{_c.C_WARN}{CUT_NOTE}{_c.C_RESET}", ''] + render_lines(dict(result, cut=False))
    if result.get('empty'):
        return [f"{_c.C_DIM}No changes to review (empty diff).{_c.C_RESET}"]
    if result.get('failed'):
        return [f"{_c.C_ERR}The review got no answer from the model.{_c.C_RESET}"]
    findings = result['findings']
    if not findings:
        n = result.get('raw_count', 0)
        tail = (f"  {_c.C_DIM}({n} lower-confidence note(s) filtered out below "
                f"{result['min']}%){_c.C_RESET}" if n else '')
        return [f"{_c.C_OK}No issues found above the confidence threshold.{_c.C_RESET}" + tail]
    lines = [f"{_c.C_BOLD}Found {len(findings)} issue(s):{_c.C_RESET}", '']
    # the pager cuts a row at the content width, so a long summary or fix is wrapped here
    width = render.content_width() - 6
    for f in findings:
        sev = render.clean(f.get('severity', '?')).lower()
        col = SEV_COLOR.get(sev, _c.C_RESET)
        loc = render.clean(f"{f.get('file', '?')}:{f.get('line', '?')}")
        cat = render.clean(f.get('category', ''))
        conf = render.clean(f.get('confidence', '?'))
        lines.append(f"{col}● {sev.upper():<8}{_c.C_RESET} {_c.C_DIM}[{cat}, "
                     f"{conf}%]{_c.C_RESET}  {loc}")
        lines += [f"    {part}" for part in render.wrap(render.clean(f.get('summary', '')), width)]
        detail = render.clean(f.get('detail')).strip()
        if detail:
            lines += [f"    {_c.C_DIM}{part}{_c.C_RESET}" for part in render.wrap(detail, width)]
        lines.append('')
    return lines


# ── TUI screen ───────────────────────────────────────────────

def review_screen(project_path, proj_folder, project_name):
    """Run a review (visible progress) and page the findings."""
    from .ui import pager, flash
    if not _git(project_path, ['rev-parse', '--is-inside-work-tree']).strip():
        flash("Not a git repository — nothing to review", ok=False, secs=1.8)
        return
    result = run_review(project_path, proj_folder)   # foreground: shows progress
    lines = render_lines(result)
    pager(('ARCHEUS', project_name, 'REVIEW'), lines,
          hint='confidence-scored review of your working changes')


# ── CLI: `archeus review [--staged|--branch BASE] [--min-confidence N] [path]` ──

def review_cli(argv):
    from .cli import _utf8_stdout
    _utf8_stdout()
    staged = '--staged' in argv
    base = None
    min_conf = None
    path = None
    it = iter(argv)
    for a in it:
        if a == '--branch':
            base = next(it, None)
            if base is None or base.startswith('-'):
                print("  --branch needs a BASE ref that does not start with '-'")
                return 1
        elif a == '--min-confidence':
            try:
                min_conf = int(next(it, '80'))
            except Exception:
                min_conf = None
        elif not a.startswith('--'):   # --staged was read before the loop
            path = a
    project_path = os.path.abspath(path or os.getcwd())
    if not os.path.isdir(os.path.join(project_path, '.git')) and \
       not _git(project_path, ['rev-parse', '--is-inside-work-tree']).strip():
        print(f"  Not a git repository: {project_path}")
        return 1
    print(f"  Reviewing {project_path} …")
    result = run_review(project_path, None, staged=staged, base=base,
                        min_confidence=min_conf, silent=True)
    from . import render
    color = _supports_color()
    for ln in render_lines(result):
        print('  ' + (ln if color else render.strip_ansi(ln)))
    return 0


def _supports_color():
    return bool(sys.stdout.isatty())
