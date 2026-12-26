"""One renderer for everything P12 hands to a harness or shows a returning
user (p12-design-gate §12.1): a checkpoint, a continuity brief, a hand-off
artifact. Markdown, deterministic from its inputs, harness-neutral, redacted,
capped, with a provenance footer. Nothing ever parses what these produce: a
rendering is a delivery, never a source of truth and never a grant.
"""

import re
from dataclasses import replace

from ..redact import redact

# a whole CSI or OSC sequence first, so no printable parameters ('[2J') are left behind
_CONTROL = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?'
                      '|[\x00-\x08\x0b-\x1f\x7f-\x9f]')
CHECKPOINT_CAP = 12000
ARTIFACT_CAP = 24000
TURNS = 40
#: what a brief or an artifact deliberately leaves out (§11.4)
NOT_INCLUDED = ('the transcript of any session', 'tool calls and their output',
                'earlier briefs', 'any approval as a permission: every action is judged again')


_HEADING = re.compile(r'(?m)^(?= {0,3}#{1,6}(?:\s|$))')


def _cap(text, cap, keep='head'):
    text = _CONTROL.sub('', text)
    text = redact(text)
    if len(text) <= cap:
        return text
    note = '\n\n[... %d characters omitted ...]\n\n' % (len(text) - cap)
    return text[:cap] + note if keep == 'head' else note + text[-cap:]


def _capped(body, tail, cap):
    """The body capped to leave room, then the tail whole: the cap keeps the head, so a
    footer joined before it is the part that got cut."""
    tail_text = '\n'.join(tail)
    return _cap('\n'.join(body), max(0, cap - len(tail_text) - 1)) + '\n' + tail_text


def _line(s):
    return ' '.join(str(s).split())


def _lines(items, fmt=str):
    return ['- %s' % fmt(x) for x in items] or ['- (none)']


def checkpoint(cp, homes=None, *, briefed=False):
    """The markdown of one checkpoint: what the next execution's prompt ends with.
    *briefed* leaves out what the worker's brief above it already states."""
    if homes is not None:
        from ..application.public import system_value
        cp = replace(cp, **system_value(cp.to_dict(), homes,
                     authored=(('objective',), ('constraints',), ('success_criteria',))))
    out = ['# Checkpoint %s' % cp.id, '',
           'Continuing task `%s` of mission `%s` (plan v%s), from execution `%s` (%s).'
           % (cp.task_id, cp.mission_id, cp.plan_version, cp.execution_id, cp.trigger), '']
    if briefed:
        cp = replace(cp, constraints=(), success_criteria=())
    else:
        out += ['## Objective', '', cp.objective or '(none)', '']
    if cp.constraints:
        out += ['## Constraints', ''] + _lines(cp.constraints) + ['']
    if cp.success_criteria:
        out += ['## Success criteria', ''] + _lines(cp.success_criteria) + ['']
    out += ['## Tasks so far', ''] + _lines(cp.completed_steps) + ['']
    out += ['## Files changed', ''] + _lines(cp.files_changed) + ['']
    out += ['## Decisions', ''] + _lines(cp.decisions) + ['']
    out += ['## Open problems', ''] + _lines(cp.open_problems) + ['']
    if cp.verification:
        out += ['## Verification', ''] + _lines(cp.verification) + ['']
    out += ['## Next action', '', cp.next_action or 'continue the task from the diff and the '
            'open problems', '', '---',
            'Derived by Archeus at event %d from the execution\'s records, never from a '
            'transcript.' % cp.as_of_seq]
    return _capped(out[:-2], out[-2:], CHECKPOINT_CAP)


def _mission(m):
    if m is None:
        return ['This session continues no mission.']
    out = ['Mission `%s` — %s: **%s**%s.' % (m['id'], _line(m['title']), m['state'],
                                              ', plan v%d' % m['plan_version']
                                              if m.get('plan_version') else '')]
    for t in m['tasks']:
        e = t.get('execution')
        out.append('- %s %s: %s%s' % (t['key'], _line(t['title']), t['state'],
                                      ' (execution %s %s)' % (e['id'], e['state']) if e else ''))
    if m['needs_you']:
        out += ['', 'Needs you (information only; approving is a separate step):']
        out += _lines(m['needs_you'], lambda a: '%s %s (%s)' % (a['kind'], a['id'], a['state']))
    return out


def _problems(problems):
    out = []
    for p in problems:
        out.append('- task %s, execution %s (%s): %s; next: %s' % (
            p['task_key'], p['execution_id'], p['trigger'],
            '; '.join(p['open_problems']) or 'none', p['next_action'] or '-'))
    return out or ['- (none)']


def _footer(ctx, head):
    pkg = ctx.get('package_id')
    return ['---', 'Rendered by Archeus at event %d from current state%s. Not included: %s.'
            % (head, '; context package %s (as of event %d, %s)'
               % (pkg, ctx['as_of_seq'], 'rebuilt' if ctx['rebuilt'] else 'reused')
               if pkg else '', '; '.join(NOT_INCLUDED))]


def brief(b):
    """The continuity brief: where the work is, what needs the user, what
    changed since this session last saw it, what is open."""
    s = b['session']
    out = ['# Since you left', '',
           'Session `%s` on %s%s, last seen at event %d.' % (
               s['id'], s['harness_id'], ' (%s)' % s['model'] if s.get('model') else '',
               s['last_seen_seq']), '', '## Where the work is', ''] + _mission(b['mission'])
    out += ['', '## What changed', '']
    groups = b['changes']['groups']
    out += ['- %s %s: %s (%d events)' % (g['ref']['kind'], g['ref']['id'], g['headline'],
                                         g['count']) for g in groups] or ['- nothing']
    if b['changes'].get('truncated'):
        out.append('- (older changes are past the retained log)')
    out += ['', '## Open problems', ''] + _problems(b['open_problems'])
    if b['missing']:
        out += ['', '## Missing', ''] + _lines(b['missing'])
    return _capped(out, [''] + _footer(b['context'], b['as_of_seq']), ARTIFACT_CAP)


CONTINUING = ('You are continuing work that was started in another session (%s). '
              'Everything below is what Archeus handed over; the other session\'s own '
              'history is not available to you.')
BACKGROUND = ('What Archeus handed over from an earlier session (%s). The other session\'s '
              'own history is not available to you.')


def handoff(source, state, turns, lead=None):
    """The artifact a hand-off target opens on: the mission from current state
    (when the source continues one) or the source's text turns (when it does
    not — the one stated exception to ADR-0004), never the source's
    provider-private state."""
    out = ['# Handed over from session %s' % source['id'], '',
           (lead or CONTINUING) % source['harness_id'], '']
    if state is not None:
        out += ['## Where the work is', ''] + _mission(state['mission'])
        out += ['', '## Open problems', ''] + _problems(state['open_problems'])
        if state['missing']:
            out += ['', '## Missing', ''] + _lines(state['missing'])
        return _capped(out, [''] + _footer(state['context'], state['as_of_seq']), ARTIFACT_CAP)
    body = ['## The conversation so far (text turns only, the last %d)' % TURNS, '']
    for role, text in turns[-TURNS:]:
        # a turn's own '## …' line is quoted: never read as one of this artifact's headings
        # controls go first: `_cap` removes them later, which would uncover a heading
        quoted = _HEADING.sub('> ', _CONTROL.sub('', '\n'.join(text.strip().splitlines())))
        body += ['### %s' % ('User' if role == 'user' else 'Assistant'), '', quoted, '']
    tail = _cap('\n'.join(body), ARTIFACT_CAP, keep='tail')
    return '\n'.join(out) + tail + '\n\n---\nDerived from the source session\'s text turns; ' \
        'tool calls, tool output and thinking were left out.'
