"""Recorded text shown to a model again: what failed in a verification, read and quoted
(p11-design-gate addendum, p13-design-gate §15). The worker's brief and the planner's
replan input share it.
"""

import json

from ..infra.artifacts import store
from ..infra.db import rows
from .domain import entities
from .homes import scrub_shape, scrub_text
from .redact import redact
from .sessions import render as sessions

ITEM_CAP = 1000
FAILED_CHECKS = 5
OUTPUT_TAIL = 1200
#: what is read of a stored output before it is cleaned: far more than is shown, so a
#: secret cut at this edge is never in the shown end
OUTPUT_READ = 16 * 1024


def clean(text, homes):
    text = redact(sessions._CONTROL.sub('', str(text)))
    return (text if homes is None else scrub_text(text, homes)).strip()


def cut(text, n):
    if len(text) <= n:
        return text
    return '%s [cut by Archeus: %d characters left out]' % (text[:n], len(text) - n)


def quoted(text, homes, n):
    """Recorded text as one quoted line, its end kept: a failing run says why last."""
    text = scrub_shape(clean(text, homes))
    if len(text) > n:
        text = '[%d characters left out] %s' % (len(text) - n, text[-n:])
    return json.dumps(text, ensure_ascii=False)


def said(text, homes, n):
    """What a person or a reviewer wrote as one quoted line, its start kept."""
    return json.dumps(cut(scrub_shape(clean(text, homes)), n), ensure_ascii=False)


def check_lines(checks, more, homes, tail=OUTPUT_TAIL):
    """The failed checks of `failures`, quoted; also read by the planner."""
    out = []
    for name, result, detail, output in checks:
        out.append('- %s: %s (%s)' % (quoted(name, homes, 200), result,
                                      quoted(detail, homes, 300)))
        if output:
            out.append('  end of its output: %s' % quoted(output, homes, tail))
    if more:
        out.append('- and %d more failed checks' % more)
    return out


def _output(sha):
    if not sha:
        return ''
    try:
        return store.get(sha)[-OUTPUT_READ:].decode('utf-8', 'replace')
    except (OSError, ValueError):
        return '(its stored output could not be read)'


def failures(conn, plan_id, subject):
    """(attempt or None, [(name, result, detail, output)], how many more failed checks,
    [criterion texts], note) of the newest execution of *subject* (a task, or the mission,
    which has none) whose verification failed under plan *plan_id*, or None."""
    # a mission's rows are one per criterion and have no execution: the newest of each counts
    latest = {(v.execution_id, v.criterion, None if subject.kind == 'mission' else v.id): v
              for v in (r.entity for r in rows.where(conn, entities.Verification, plan_id=plan_id))
              if v.subject == subject}
    bad = [v for v in latest.values() if v.state == 'FAILED']
    if not bad:
        return None
    last = bad[-1]
    mine = [v for v in bad if v.execution_id == last.execution_id]
    e = rows.get(conn, entities.Execution, last.execution_id) if last.execution_id else None
    red = [c for v in mine for c in v.checks if c['result'] in ('fail', 'error')]
    checks = [(c['name'], c['result'], c.get('detail', ''), _output(c.get('output_sha256')))
              for c in red[:FAILED_CHECKS]]
    criteria = [c['text'] for v in mine for c in v.criteria
                if c.get('result') == 'failed' and c.get('text')]
    notes = [v.note for v in mine if v.note and v.note.strip()]
    return (e.entity.attempt if e else None, checks, len(red) - len(checks), criteria,
            notes[-1] if notes else '')
