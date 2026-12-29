"""How a row looks, in the terminal (p17-design-gate A2): the Python side of the
SPA's `state/present.ts` and `graph/relations.ts`, function for function. Every
function maps fields Core returned to text; none decides what a state means,
whether an action is allowed, where work runs or whether it is done. The shared
cases in `clients/app/test/fixtures/parity.json` run against both sides.
"""

import datetime
import math
import re

from ...core.domain.instants import instant
from ._tables import CLASSES, EDGE_WORDS, LABELS, PRESENTATION, TRIGGERS

#: Triggers that need a recorded card (fyq1656, Q414): only planning.hold raises them, so
#: the TUI never offers them from a table row.
CARD_TRIGGERS = frozenset(('challenge_raised',))


def offers(machine, state, *trigger):
    """Whether the state machine has *trigger* from *state* at all — what a
    command may be offered for. Whether it may fire now is Core's."""
    have = [t for t in TRIGGERS.get(machine, {}).get(state, []) if t not in CARD_TRIGGERS]
    return any(t in have for t in trigger)


def present(machine, state):
    """An unknown state is shown as itself, neutral, never guessed into a class. A state
    that is not a string (Core of another version) is neutral and has no label."""
    text = isinstance(state, str)
    cls = PRESENTATION.get(machine, {}).get(state) if text else None
    if not cls:
        return {'cls': 'neutral', 'glyph': '?', 'role': 'text-2', 'label': state if text else None}
    c = CLASSES[cls]
    return {'cls': cls, 'glyph': c['glyph'], 'role': c['role'],
            'label': LABELS.get(machine, {}).get(state, state)}


def badge(machine, state):
    look = present(machine, state)
    return {'glyph': look['glyph'], 'label': look['label'] or state, 'role': look['role'],
            'cls': look['cls']}


_UNCANCELLABLE = {
    'RUNNING': 'The task is running: stop its execution first.',
    'ROUTING': 'The task is being dispatched: try again in a moment.',
    'AWAITING_APPROVAL': 'The task waits for your approval: decide that first.',
    'VERIFYING': 'The task is being verified: wait for the verdict.',
}


def task_cancel(mission, in_force, tasks, key):
    """Owner Q444: why the task *key* cannot be cancelled now (None when Core would take
    it) and what the confirmation says. Core decides; this spares a refused press."""
    t = next(x for x in tasks if x['key'] == key)
    why = ('The mission has ended.' if mission in ('COMPLETED', 'CANCELLED', 'FAILED') else
           'This plan is not in force.' if not in_force else
           None if offers('task', t['state'], 'cancel') else
           _UNCANCELLABLE.get(t['state'], 'The task is already closed.'))
    # Core's cascade (Q438): every pending task that waits for a cancelled one, however far
    gone = {key} | {x['key'] for x in tasks if x['state'] == 'CANCELLED'}
    after, more = set(), True
    while more:
        more = False
        for x in tasks:
            if (x['state'] == 'PENDING' and x['key'] not in gone
                    and gone.intersection(x.get('depends_on') or ())):
                gone.add(x['key'])
                after.add(x['key'])
                more = True
    confirm = 'Cancel task %s · %s. A cancelled task does not come back. ' % (t['key'], t['title'])
    confirm += ('These tasks depend on it and are cancelled too when the mission next runs: %s.'
                % ', '.join('%s · %s' % (x['key'], x['title']) for x in tasks if x['key'] in after)
                if after else 'No other task depends on it.')
    confirm += (' That leaves no task to run, so there will be no result and the mission will '
                'be blocked.' if all(x.get('kind') == 'human' or x['key'] in gone for x in tasks)
                else ' You will have to accept the result without what was cancelled.')
    if mission in ('BLOCKED', 'PAUSED'):
        confirm += ' The mission stays %s until you resume it.' % mission.lower()
    return {'why': why, 'confirm': confirm}


def handback_said(e, task):
    """Q321: what an attempt's incomplete end-of-work report holds, in words; None when it
    holds nothing. Core counts every attempt of the plan in force, not only the last."""
    if not e.get('report_status') or e.get('handback_waiver'):
        return None
    return ('Attempt %s of %s ended %s (goal, decisions taken, next steps). The mission cannot '
            'be marked Done, your Accept included, until you waive the report with a reason.'
            % (e['attempt'], task, 'without its report'
               if e['report_status'] == 'report_missing' else 'with an incomplete report'))


# ── a policy rule of the person's own ──

_ONE_OF = {'branches': 'branch', 'paths': 'path', 'hosts': 'host', 'environments': 'environment'}
_WARNING = {'DENY': 'A deny is locked: a more specific rule cannot undo it.',
            'ALLOW': 'An allow lets agents act without asking you.',
            'ALLOW_WITHIN_BOUNDARY':
                'Inside these limits an allow lets agents act without asking you.'}


def rule_form(d, today, missions):
    """The rule a draft stands for, the action it is tried on, and why it cannot be sent
    yet (the SPA's ruleForm). A project rule is tried inside that project's newest mission:
    the simulation has no other way to say which project it is in. Core judges both."""
    patterns = [x.strip() for x in d['patterns'].split(',') if x.strip()]
    example = d['example'].strip()
    where, limit = d['where'], d['limit']
    limited = d['decision'] == 'LIMIT'
    decision = 'ALLOW_WITHIN_BOUNDARY' if limited else d['decision']
    expires = d['expires']
    why = ('Choose the %s.' % where if where != 'all' and not d['ref'] else
           'Say which %s are allowed.' % limit if limited and not patterns else
           'Give one %s to try the rule on.' % _ONE_OF[limit] if limited and not example else
           'The expiry is today or later, written YYYY-MM-DD.'
           if expires and not (re.match(r'\d{4}-\d{2}-\d{2}\Z', expires) and expires >= today)
           else None)
    mission = None
    if where == 'mission':
        mission = d['ref'] or None
    elif where == 'project':
        mine = [m['id'] for m in missions if m.get('project_id') == d['ref']]
        mission = mine[-1] if mine else None
    action = {'class': d['cls'], 'target': '(any)'}
    if limited and example:
        action.update({'paths': [example]} if limit == 'paths' else {_ONE_OF[limit]: example})
    return {
        'why': why,
        'untried': ('This project has no mission yet, so the rule cannot be tried on it.'
                    if where == 'project' and not mission else None),
        'warning': _WARNING.get(decision),
        'rule': {'scope_level': {'all': 'USER', 'project': 'PROJECT', 'mission': 'MISSION'}[where],
                 'scope_ref': None if where == 'all' else d['ref'],
                 'action_class': d['cls'], 'decision': decision,
                 'boundary': {limit: patterns} if limited else None,
                 'outside': d['outside'] if limited else 'ASK',
                 'expires_at': expires + 'T23:59:59Z' if expires else None},
        'action': action,
        'mission_id': mission}


def rule_limits(r):
    """A rule's limits and expiry in words, '' when it has none."""
    out = []
    b = r.get('boundary')
    if b:
        out += ['only on %s %s' % (k.replace('_', ' '), ', '.join(v) if isinstance(v, list) else v)
                for k, v in b.items()]
        if r.get('outside') == 'DENY':
            out.append('denied elsewhere')
    if isinstance(r.get('expires_at'), str):
        out.append('until ' + r['expires_at'][:10])
    return ' · '.join(out)


def stop_confirm(mission):
    """What Stop says before it is sent: an executing mission becomes blocked, a paused one
    stays paused."""
    return ('Stop every execution of this mission now. Their processes are killed; %s, and '
            'resuming it dispatches the work again.'
            % ('the mission stays paused' if mission == 'PAUSED'
               else 'the mission waits for you, blocked'))


# ── connecting an account ──

_LOGINS = {
    'claude_code': {
        'env': 'CLAUDE_CONFIG_DIR', 'run': 'claude',
        'then': 'Type /login in it, sign in, then exit.',
        'blank': 'Leave the folder empty to use the login Claude Code already has on the '
                 'computer running Archeus (normally the .claude folder in your user folder). '
                 'A second account needs its own folder.'},
    'pi': {
        'env': 'PI_CODING_AGENT_DIR', 'run': 'pi', 'then': 'Sign in when pi asks, then exit.',
        'blank': 'pi needs its folder, as a full path (normally .pi/agent in your user '
                 'folder).'},
}
_NO_LOGIN_KIND = 'For Claude Code, Archeus can only check a subscription sign-in.'


# ── automations (present.ts triggerText, templateText, automationForm, simulationText) ──

_UNITS = {'s': 'second', 'm': 'minute', 'h': 'hour', 'd': 'day'}
_SECONDS = {'m': 60, 'h': 3600, 'd': 86400}


def _js(v):
    """A scalar as the SPA's String() writes it."""
    if v is None or isinstance(v, bool):
        return {None: 'null', True: 'true', False: 'false'}[v]
    return str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)


def _every(every):
    m = re.fullmatch(r'([0-9]+)([smhd])', str(every))
    if not m:
        return '—' if every is None else str(every)
    n, unit = int(m.group(1)), _UNITS[m.group(2)]
    return unit if n == 1 else '%d %ss' % (n, unit)


def trigger_text(t):
    t = t if isinstance(t, dict) else {}
    if t.get('kind') == 'schedule':
        return 'Every %s' % _every(t.get('every'))
    where = t.get('where') if isinstance(t.get('where'), dict) else {}
    tests = []
    for k, v in where.items():
        name = (k[:1].upper() + k[1:]).replace('_', ' ').lower()
        if not isinstance(v, dict):
            tests.append('%s is %s' % (name, _js(v)))
        elif 'glob' in v:
            tests.append('%s matches %s' % (name, v['glob']))
        else:
            tests.append('%s does not match %s' % (name, v.get('not_glob')))
    kind = t.get('type')
    return 'When a %s event happens%s' % ('recorded' if kind is None else kind,
                                          ', where ' + ' and '.join(tests) if tests else '')


def template_text(t):
    t = t if isinstance(t, dict) else {}
    crit = t.get('success_criteria')
    n = len(crit) if isinstance(crit, list) else 0
    title, objective = ('' if t.get(k) is None else t[k] for k in ('title', 'objective'))
    return 'Start a mission “%s”: %s%s' % (
        title, objective, ' (%d success %s)' % (n, 'criterion' if n == 1 else 'criteria') if n else '')


def automation_form(d):
    """The create command a draft stands for, and why it cannot be sent yet: Core's
    period bounds (matcher.py: a minute to 7 days). Core judges the rest."""
    count = d['count'].strip()
    n = int(count) if re.fullmatch(r'[0-9]{1,6}', count) else 0
    seconds = n * _SECONDS.get(d['unit'], 0)
    name, title, objective = (d[k].strip() for k in ('name', 'title', 'objective'))
    why = ('Give the automation a name.' if not name else
           'How often is a whole number of minutes, hours or days: from 1 minute to 7 days.'
           if not 60 <= seconds <= 7 * 86400 else
           'Give the mission a title.' if not title else
           'Say what the mission should do.' if not objective else None)
    crit = [{'text': x.strip(), 'check': 'human'} for x in d['criteria'].split('\n') if x.strip()]
    return {'why': why, 'body': {
        'name': name, 'project_id': d['project'] or None,
        'trigger': {'kind': 'schedule', 'every': '%d%s' % (n, d['unit'])},
        'template': {'title': title, 'objective': objective, 'success_criteria': crit}}}


def _times(n, one):
    return '%d %s%s' % (n, one, '' if n == 1 else 's')


def simulation_text(s):
    """Core's simulate answer in words. `refused` and a hit's `denied` are Core's."""
    if s.get('refused'):
        return ['Core could not try it: %s' % s['refused'], 'Nothing was started.']
    tail = 'Nothing was started. The depth and hourly limits are not tried.'
    days = s['days']
    if isinstance(s.get('scheduled'), int):
        return ['If it had been on for the last %d days it would have come due %s.'
                % (days, _times(s['scheduled'], 'time')), tail]
    hits, n = s['matched'], len(s['matched'])
    if not n:
        return ['In the last %d days it would have fired on no event (%d of that type looked at).'
                % (days, s.get('examined') or 0), tail]
    # 1000 is Core's cap on the hits it returns (outbox.MAX_LIMIT)
    out = ['In the last %d days it would have fired on %s%d of %s:'
           % (days, 'at least ' if n >= 1000 else '', n,
              _times(n if s.get('examined') is None else s['examined'], 'event'))]
    for m in hits[:20]:
        x = m.get('subject') or {}
        out.append('Event %s · %s · %s %s%s' % (
            m.get('seq'), str(m.get('at') or '')[:10], x.get('kind') or '?', x.get('id') or '',
            ' (an agent’s own run produced it: nothing would start)' if m.get('denied') else ''))
    return out + (['…and %d more.' % (n - 20)] if n > 20 else []) + [tail]


def account_form(harness, kind, folder):
    """What the add-account form says for this harness, login kind and folder: why it
    cannot be sent (None when Core would take it), what a blank folder means, a warning."""
    why = ('Give the full path of the folder, not a shortened one.'
           if folder and not re.match(r'([A-Za-z]:[\\/]|\\\\|/)', folder) else
           'pi needs the full path of its folder.' if not folder and harness == 'pi' else None)
    return {'why': why,
            'hint': _LOGINS.get(harness, {}).get(
                'blank', 'Leave the folder empty for this harness’s default login.'),
            'note': (_NO_LOGIN_KIND if harness == 'claude_code' and kind != 'subscription_oauth'
                     else None)}


def account_added(harness, kind, health, folder):
    """What the login check found for a new account, and how to log in when it found none.
    *folder* is what the person typed: Core does not send an account's folder back."""
    if health == 'AVAILABLE':
        return {'text': 'Login found. Archeus can use this account.', 'steps': []}
    if health != 'UNAUTHENTICATED':
        return {'text': 'Added. Archeus could not check the login, so no work is sent to this '
                        'account.', 'steps': []}
    if harness == 'claude_code' and kind != 'subscription_oauth':
        return {'text': 'Added, but no login was found. ' + _NO_LOGIN_KIND, 'steps': []}
    login = _LOGINS.get(harness)
    if not login:
        steps = ['Log in with the harness’s own program, in that folder.']
    elif folder:                                 # the folder's shape says which system it is on
        steps = ["Run: %s='%s' %s" % (login['env'], folder.replace("'", "'\\''"), login['run'])
                 if folder.startswith('/') else
                 "Run in PowerShell: $env:%s = '%s'; %s" % (
                     login['env'], folder.replace("'", "''"), login['run']),
                 login['then']]
    else:
        steps = ['Run: %s' % login['run'], login['then']]
    return {'text': 'Added, but no login was found. Log in as below, then press “Check login '
                    'again” on this account.', 'steps': steps}


def is_done(machine, state):
    """A mission is Done only when COMPLETED — verified and reviewed (P13)."""
    return present(machine, state)['cls'] == 'done'


def presence_label(p):
    """P15 presence: a transport observation, never a person."""
    n = p['connections']
    counted = 'connected (%d %s)' % (n, 'stream' if n == 1 else 'streams') \
        if isinstance(n, int) else 'connected'
    return {'connected': counted,
            'recent': 'seen in the last minute', 'absent': 'not connected',
            'revoked': 'revoked'}.get(p['state'], p['state'])


def _str(v):
    return v if isinstance(v, str) and v else None


def resource_line(r):
    """Harness, model and account as three labelled fields, never merged; a
    missing value is shown as missing, not borrowed from another field."""
    out = [{'key': 'harness', 'label': 'Harness', 'value': _str(r.get('harness_id')) or '—'},
           {'key': 'model', 'label': 'Model', 'value': _str(r.get('model')) or '—'},
           {'key': 'account', 'label': 'Account', 'value': _str(r.get('account_id')) or '—'}]
    if _str(r.get('effort')):
        out.append({'key': 'effort', 'label': 'Effort', 'value': r['effort']})
    return out


def status_line(m):
    """The mission status line, from rows only."""
    tasks = m.get('tasks') or []
    pa = m.get('pending_approval')
    if m['state'] == 'APPROVAL_REQUIRED' and pa:
        if pa['kind'] == 'plan':
            v = m.get('plan_version')
            return 'Waiting: approve plan v%s' % ('?' if v is None else v)
        return 'Waiting: approve a %s step' % pa['kind']
    pb = m.get('planning_blocked')
    if isinstance(pb, dict):
        qs = pb.get('questions') or []
        if pb.get('kind') == 'policy':
            return 'Blocked: the policy denies this plan'
        if qs:
            return 'Waiting: %s' % qs[0]
        return 'Waiting: planning needs your answer (%s)' % pb.get('kind')
    running = [t for t in tasks if t['state'] in ('RUNNING', 'ROUTING')]
    if m['state'] == 'EXECUTING' and running:
        done = sum(1 for t in tasks if t['state'] in ('SUCCEEDED', 'SKIPPED'))
        return '%s · %d of %d tasks done' % (running[0].get('title') or '—', done, len(tasks))
    return ''


def state_sentence(active, needs_you):
    """ADR-0027 §5's state sentence, word for word the SPA's `stateSentence`
    (`state/now.ts`; rulebook §46.4 S-3): two counts in words, no greeting."""
    def count(n, one, many):
        return '%d %s' % (n, one if n == 1 else many)
    # None: Core's read failed or gave no figure. Unknown is not 0, so no reassurance
    # (p17 section 0; the same "is unavailable" wording Doc.load uses)
    if active is None or needs_you is None:
        return 'Archeus state is unavailable.'
    doing = ('Archeus is working on %s.' % count(active, 'mission', 'missions')
             if active else 'Archeus is idle.')
    return '%s %s' % (doing, '%s you.' % count(needs_you, 'needs', 'need')
                      if needs_you else 'Nothing needs you.')


def explain_state(x):
    """The recorded reasons for a mission's state, most specific first; when no
    row explains it, it says so instead of guessing. No reasoning is read."""
    m = x['mission']
    if m['state'] == 'COMPLETED':
        return [{'text': 'Completed: its result was verified, and a review accepted it.',
                 'source': 'mission.state'}]
    if m['state'] == 'CANCELLED':
        return [{'text': 'Cancelled.', 'source': 'mission.state'}]
    out = []
    pb = m.get('planning_blocked')
    if pb:
        qs = pb.get('questions') or []
        text = ('The policy denies this plan.' if pb.get('kind') == 'policy'
                else 'Planning asks: %s' % '; '.join(qs) if qs
                else 'Planning is blocked (%s).' % pb.get('kind'))
        out.append({'text': text, 'source': 'mission.planning_blocked'})
    a = x.get('approval')
    if a and a['state'] == 'PENDING':
        until = ' until %s' % a['expires_at'] if a.get('expires_at') else ''
        out.append({'text': 'A %s approval waits for you%s.' % (a['kind'], until),
                    'source': 'approval'})
        if a.get('eligible') is False and a.get('eligible_why'):
            out.append({'text': 'It cannot be decided now: %s.' % a['eligible_why'],
                        'source': 'approval.eligible_why'})
    pol = x.get('policy')
    if pol and pol['decision'] == 'DENY':
        out.append({'text': 'Policy: %s' % pol['reason'], 'source': 'policy_decision'})
    route = x.get('route')
    if route and route.get('result') in ('blocked', 'ask'):
        when = ' (retry after %s)' % route['unblock_at'] if route.get('unblock_at') else ''
        explanation = route.get('explanation')
        out.append({'text': 'Routing: %s%s' % (route['result'] if explanation is None
                                              else explanation, when),
                    'source': 'route_decision'})
    e = x.get('execution')
    if e:
        r = e.get('stop_reason') or e.get('exit_reason')
        if r:
            look = present('execution', e['state'])['label'] or 'in an unknown state'
            out.append({'text': 'The last execution %s: %s.' % (look.lower(), r),
                        'source': 'execution'})
    v = x.get('verification')
    if v and v['state'] != 'PASSED':
        failed = [c['name'] for c in v.get('checks') or [] if c['result'] not in ('pass', 'skip')]
        out.append({'text': 'Verification: %s%s.' % (present('verification', v['state'])['label'],
                                                     ' (%s)' % ', '.join(failed) if failed
                                                     else ''),
                    'source': 'verification'})
    rv = x.get('review')
    if rv and rv['state'] != 'ACCEPTED' and rv.get('verdict'):
        out.append({'text': 'Review verdict: %s.' % rv['verdict'], 'source': 'review'})
    return out or [{'text': 'No recorded reason.', 'source': 'none'}]


def _round(x):
    return math.floor(x + 0.5)            # JavaScript's Math.round, not banker's rounding


def _fmt(s):
    if s < 3600:
        return '%d min' % max(1, _round(s / 60))
    if s < 86400:
        return '%d h' % _round(s / 3600)
    return '%d d' % _round(s / 86400)


def _ms(iso):
    t = instant(iso)
    return None if t is None else t.timestamp() * 1000


def ago(iso, now_ms):
    """Relative time, for display only (never styled as data)."""
    if not iso:
        return '—'
    then = _ms(iso)
    if then is None:
        return '—'
    s = _round((now_ms - then) / 1000)
    if s < 0:
        return 'in %s' % _fmt(-s)
    return 'just now' if s < 45 else '%s ago' % _fmt(s)


def reset_text(iso, now_ms):
    """A limited account's reset (P21 D12): "resets in 5 min", or "reset due" once the
    instant has passed while Core still reports LIMITED (the reset worker has not run)."""
    then = _ms(iso)
    if then is not None and then <= now_ms:
        return 'reset due'
    return 'resets %s' % ago(iso, now_ms)


# ── relations (the list form of the graph capability, p16 §20) ──────────────
# Core's graph route assembles every edge (p19-design-gate B1); the TUI only
# says them in the clients' one vocabulary (relations.ts edgeWords/edgeRows).

def _count(v):
    """A figure Core sent that can be drawn: a finite number that is not a bool."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return v if isinstance(v, int) or math.isfinite(v) else None


def consumption_text(led):
    """Today's consumption of an account (ADR-0048 §3, G12): a figure not fully
    reported is a lower bound, and nothing reported is unknown, never 0. Work
    still in flight has not written its usage yet, so it is unknown while it runs."""
    busy = led['running']

    def one(n, done, say, what):
        if done and not busy:
            return say(n)
        if n:
            return 'at least ' + say(n)
        return what + ' unknown' + (' (%d running)' % busy if busy else '')
    tokens, tokens_done = led['tokens_today'], led['complete']['tokens']
    if _count(tokens) is None:
        tokens, tokens_done = 0, False
    cost, cost_done = led['cost_today'], led['complete']['cost']
    if _count(cost) is None:
        cost, cost_done = 0, False
    return '%s · %s' % (
        one(tokens, tokens_done, '{:,} tokens'.format, 'tokens'),
        one(cost, cost_done, lambda n: '$%.2f' % n, 'cost'))


def usage_text(u, now_ms):
    """An account's newest usage reading in words (the SPA's usageText, held
    equal by parity.json): a window not reported is unknown, never 0."""
    if not u:
        return 'not observed'
    resets = u.get('resets_at') or {}
    w = []
    for k, pct in (u.get('windows') or {}).items():
        at = resets.get(k)
        w.append('%s %s%s' % (k.replace('_', ' ').lower(),
                              'unknown' if pct is None else '%s%%' % pct,
                              ' (resets %s)' % ago(at, now_ms) if at else ''))
    observed = u.get('observed_at')
    seen = ''
    if isinstance(observed, (int, float)) and not isinstance(observed, bool):
        try:
            iso = datetime.datetime.fromtimestamp(observed, datetime.timezone.utc).isoformat(
                timespec='milliseconds').replace('+00:00', 'Z')
        except (OverflowError, ValueError, OSError):
            iso = None
        if iso:
            seen = ', observed %s' % ago(iso, now_ms)
    return '%s%s%s' % (' · '.join(w) or 'no window reported', seen,
                       ' from %s' % u['source'] if u.get('source') else '')


def consumers_text(c):
    """What runs on an account now (ADR-0043 §3, G8): its live work, by name."""
    if not c:
        return 'nothing'
    return '; '.join('an own call for the %s' % (x.get('purpose') or '').replace('_', ' ')
                     if x['kind'] == 'own_call' else '%s attempt %s' % (x.get('task_key'),
                                                                      x.get('attempt'))
                     for x in c)


def edge_words(field, holder, rel=None):
    """An edge's words at the row holding its field, or at the row it names; a
    `Relation` row says its own `rel`."""
    if field.startswith('relations.'):
        rel = rel or field[len('relations.'):]
        return rel if holder else '%s (from)' % rel
    w = EDGE_WORDS.get(field)
    return w[0 if holder else 1] if w else field


def edge_rows(edges, of):
    """The Relations list of *of* from Core's graph read focused on it: every
    edge incident to it, said from its end; containment is the graph's alone."""
    out = []
    for e in edges:
        if e.get('structural'):
            continue
        holder = e['from'] == of
        if not holder and e['to'] != of:
            continue
        row = {'rel': edge_words(e['field'], holder, e.get('rel')),
               'to': e['to'] if holder else e['from'], 'field': e['field']}
        if e.get('tier'):
            row['tier'] = e['tier']
        if e.get('inactive'):
            row['inactive'] = True
        out.append(row)
    return out


#: P20 (ADR-0049): what became of one item an execution's settings sources load
INVENTORY_STATUS = {'excluded': 'excluded', 'opted_in': 'opted in',
                    'not_excludable': 'loaded, not excludable',
                    'recorded_only': 'loaded, recorded only (fallback)',
                    'not_found': 'opted in, not found',
                    'builtin': "loaded, built into the CLI (outside Archeus's controls)"}
INVENTORY_TYPE = {'hook': 'hook', 'permission': 'permission rule', 'plugin': 'plugin',
                  'skill': 'skill', 'mcp_server': 'MCP server', 'claude_md': 'CLAUDE.md',
                  'managed_settings': 'managed settings', 'unreadable': 'unreadable file'}


def inventory_lines(inv):
    """[label, text] rows of an execution's recorded inventory (ADR-0049): the
    flags it was spawned with, then every item and what became of it. Words
    only; what was excluded is Core's record, never decided here."""
    if not inv:
        return [['Inherited settings', 'not recorded for this execution']]
    if inv.get('unavailable'):
        return [['Inherited settings', inv['unavailable']]]
    f = inv.get('flags') or {}

    def names(xs):
        return ', '.join(xs) or 'none'
    rows = [['Settings sources loaded', names(f.get('setting_sources') or [])],
            ['MCP servers', 'only the opted in: ' + names(
                [s['name'] for s in f.get('mcp_servers') or []])],
            ['Skills', 'disabled' if f.get('disable_slash_commands')
             else 'enabled: a skill is opted in'],
            ['Plugins for this session', names([d['name'] for d in f.get('plugin_dirs') or []
                                                if d.get('path')])],
            ['Observed on a real run', 'yes' if inv.get('observed') else
             'no: predicted before the spawn']]
    for i in inv.get('items') or []:
        rows.append(['%s (%s)' % (INVENTORY_TYPE.get(i['type'], i['type']), i['source']),
                     '%s: %s' % (i['name'], INVENTORY_STATUS.get(i['status'], i['status']))])
    if inv.get('truncated'):
        rows.append(['More', 'the record was cut; not every item is listed'])
    return rows


# ── can Archeus use this tool (state/toolsetup.ts, function for function) ──

TOOL_STATES = {'ready': 'Ready', 'limited': 'Usable with limits', 'not': 'Not usable',
               'unknown': 'Not known'}
_AGAIN = 'Read this page again; if it stays, restart Core.'
_NEXT = {'UNAUTHENTICATED': 'Sign in to its folder, then press Check login again on the account '
                            'under Accounts.',
         'LIMITED': 'Wait for the provider limit to reset, or add another account.'}


def _held_back(mine, rotation):
    """The ids Core would not use because rotating across subscriptions is not permitted."""
    if rotation == 'permitted':
        return set()
    subs = [a for a in mine
            if a.get('resource_policy') and a.get('auth_kind') == 'subscription_oauth']
    subs.sort(key=lambda a: (a['resource_policy'].get('priority', math.inf), a['id']))
    return {a['id'] for a in subs[1:]}


def _health(a):
    return present('account_health', a['health'])['label'] or str(a['health'])


def _verdict(name, h, row, mine, held, can, term, harnesses, updates):
    if harnesses is None:
        return 'unknown', 'The list of tools Archeus runs could not be read.', _AGAIN
    programs = (row or {}).get('programs')
    looked = ' (looked for: %s)' % ', '.join(programs) if programs else ''
    missing = ('not', '%s was not found on the computer running Archeus%s.' % (name, looked),
               'Install %s there, then read this page again.' % name)
    nothing = 'Nothing to set up here: use %s on its own.' % name
    cannot = 'not', 'Archeus cannot run work with %s yet.' % name, nothing
    if h is None:
        return missing if row['state'] == 'not_installed' else cannot
    if h.get('unprobed'):
        return ('unknown', 'Archeus could not look for %s.' % name,
                'Restart Core and read this page again; Core’s log names the failure.')
    if not h['installed']:
        if row is None and updates is not None:
            return ('not', 'Archeus does not find %s, or it is switched off in its settings.'
                    % name, 'Install it, or switch it on in the settings, then read this page '
                    'again.')
        if row is not None and row['state'] != 'not_installed':
            return ('not', 'The version check finds %s, but the part of Archeus that runs it '
                    'does not.' % name, _AGAIN)
        return missing
    if not can:
        return cannot
    opens = 'interactive' in (h.get('capabilities') or ())
    blocked = 'limited' if opens else 'not'
    still = ' It can still open sessions.' if opens else ''
    if all(c == 'open sessions' for c in can):
        return ('limited', 'Archeus can only open sessions with %s.' % name,
                'Open one from Control > Sessions.')
    if term is None:
        return 'unknown', 'Whether you allow automated calls could not be read.', _AGAIN
    if term != 'permitted':
        why = ('You have not said whether Archeus may make automated calls with %s, so it sends '
               'it no work.' if term == 'unknown'
               else 'You refused automated calls with %s, so Archeus sends it no work.') % name
        return (blocked, why + still, 'If your provider’s terms allow it, run on the computer '
                'running Archeus: archeus terms %s permit' % h['id'])
    if mine is None:
        return 'unknown', 'The accounts could not be read.', _AGAIN
    b = h.get('breaker')
    if h.get('execution') and b:
        if b['state'] == 'open':
            return ('limited', '%s failed to start, so no mission starts on it for now: %s.'
                    % (name, b['error'] or 'no reason recorded'),
                    'Wait until %s, or fix what the error names.' % b['until'])
        return ('limited', '%s failed to start not long ago; one task may try now.' % name,
                'Resume a mission to try it again.')
    if not mine:
        return ('limited', 'No account is added for %s: Archeus would use the sign-in %s already '
                'has, unchecked and without your limits.' % (name, name),
                'Add an account under Accounts.')
    routed = [a for a in mine if a.get('resource_policy') and a['id'] not in held]
    if not any(a['health'] in ('AVAILABLE', 'CONSTRAINED') for a in routed):
        weak = next((a for a in routed if a['health'] == 'DEGRADED'), None)
        if weak:
            return ('limited', 'No account of %s is healthy: %s is %s, used only as a fallback.'
                    % (name, weak['label'], _health(weak)),
                    'Add another account, or wait for a run on it to succeed.')
        why = ', '.join('%s is %s' % (a['label'], _health(a) if a.get('resource_policy')
                                      else 'left out: it has no resource rules') for a in mine)
        return (blocked, 'No account of %s can take work: %s.%s' % (name, why, still),
                _NEXT.get(routed[0]['health'] if routed else '',
                          'Add another account under Accounts.'))
    if updates is None:
        return 'unknown', 'The versions could not be read.', _AGAIN
    state = (row or {}).get('state')
    if state == 'not_installed':
        return ('limited', 'Archeus can start %s, but the version check does not find it.' % name,
                _AGAIN)
    about = 'press Check for updates in Control > About'
    nxt = ('An update is waiting%s' % ('; run: %s' % row['command'] if row['command'] else '.')
           if state == 'update_available'
           else 'Nothing is needed. To learn whether it is current, %s.' % about
           if state == 'not_checked'
           else 'Nothing is needed. The last update check failed; %s to try again.' % about
           if state == 'check_failed' else 'Nothing to do.')
    return 'ready', 'Archeus can %s.' % ', '.join(can), nxt


def tool_setup(harnesses, updates, accounts, terms):
    """One row per tool, from four reads Core answers; a failed read is None, never "ready"."""
    rows = {r['id']: r for r in updates or () if r['id'] != 'archeus'}
    by = {h['id']: h for h in harnesses or ()}
    out = []
    for id_ in sorted(set(by) | set(rows)):
        h, row = by.get(id_), rows.get(id_)
        name = row['name'] if row else id_
        term = next((t for t in terms or () if t['id'] == id_), None)
        mine = None if accounts is None else [a for a in accounts if a.get('harness_id') == id_]
        held = _held_back(mine or [], term and term.get('rotation'))
        caps = (h or {}).get('capabilities') or ()
        can = [] if not (h and h['installed']) else [word for word, yes in (
            ('run missions', h.get('execution')),
            ('open sessions', 'interactive' in caps),
            ('answer its own calls', h.get('calls') and 'headless' in caps)) if yes]
        state, why, nxt = _verdict(name, h, row, mine, held, can,
                                   None if terms is None else (term or {}).get('headless', 'unknown'),
                                   harnesses, updates)
        out.append({'id': id_, 'name': name, 'programs': (row or {}).get('programs') or [],
                    'update': row, 'can': can, 'state': state, 'why': why, 'next': nxt,
                    'accounts': ['%s: %s%s' % (a['label'], _health(a), ', no resource rules, so '
                                 'never used' if not a.get('resource_policy') else ', not used '
                                 'until you allow rotation' if a['id'] in held else '')
                                 for a in mine or ()]})
    return out


# ── what Archeus knows (the SPA's state/knowledge.ts) ──

KNOWLEDGE_TYPES = ('FACT', 'DECISION', 'LESSON', 'PREFERENCE', 'STANDARD', 'ARCHITECTURE',
                   'REFERENCE', 'ENTITY')
#: `PAST` is not a Core state: confirmed, with a valid-until date that has gone by
KNOWLEDGE_STATES = ('', 'CANDIDATE', 'CONFIRMED', 'PAST', 'SUPERSEDED', 'RETRACTED', 'EXPIRED')
PAST_WORDS = 'confirmed, past its valid-until date'
NO_PROJECT = 'none'
NO_PROJECT_WORDS = 'No project (rules that hold everywhere)'


def past_due(k, now_ms):
    """As Core's context assembly reads it: an end that cannot be read has passed."""
    until = k.get('valid_until')
    if until is None:
        return False
    try:                                    # not instant(): it ends at the year 3000
        at = datetime.datetime.fromisoformat(until.replace('Z', '+00:00'))
    except (ValueError, AttributeError):
        return True
    utc = datetime.timezone.utc
    return datetime.datetime.fromtimestamp(now_ms / 1000, utc) > (
        at if at.tzinfo else at.replace(tzinfo=utc))


def filter_items(items, project, state, type_, now_ms):
    return [k for k in items
            if (project != NO_PROJECT or not k.get('project_id'))
            and (not state or (k['state'] == 'CONFIRMED' and past_due(k, now_ms)
                               if state == 'PAST' else k['state'] == state))
            and (not type_ or k['type'] == type_)]


def known_numbers(items, now_ms):
    """(totals, [(type, numbers)]); a number is (n, words, state, type), and one of 0
    is said in words with nothing to open."""
    def num(state, type_, words):
        n = len(filter_items(items, '', state, type_, now_ms))
        return n, words(n), state, type_

    confirmed = num('CONFIRMED', '', lambda n: '%d confirmed' % n if n
                    else 'Nothing confirmed yet.')
    waiting = num('CANDIDATE', '', lambda n: '%d waiting for confirmation' % n if n
                  else 'Nothing waits for confirmation.')
    past = num('PAST', '', lambda n: 'None of the confirmed is past its valid-until date.'
               if not n else '1 confirmed item is past its valid-until date' if n == 1
               else '%d confirmed items are past their valid-until date' % n)
    types = []
    for t in KNOWLEDGE_TYPES:
        nums = [x for x in (
            num('CONFIRMED', t, lambda n: '%d confirmed' % n),
            num('CANDIDATE', t, lambda n: '%d waiting for confirmation' % n),
            num('PAST', t, lambda n: '%d past %s valid-until date'
                % (n, 'its' if n == 1 else 'their'))) if x[0]]
        if nums:
            types.append((t, nums))
    return [confirmed, waiting, past] if confirmed[0] else [confirmed, waiting], types


#: said before a code that gives `admin` is made (fyq1815); the app's form says the same words
ADMIN_WARNING = (
    'With admin rights this device can add folders, on this computer or on the network, to a project (not a '
    'tool’s account folder or Archeus’s own data, nor one that contains them), change the rules for what agents may do '
    'and how much they do on their own, create and switch on automations that start agents, '
    'change what new sessions use and accounts may spend, and revoke your other paired '
    'devices. It can merge a worktree into your branch. It has to choose a PIN when it pairs, '
    'and these ask for that PIN: adding a network folder or mapped drive, a change to the '
    'rules, letting agents do more on their own, '
    'creating or switching on an automation, raising or lifting a spending limit (also a '
    'project’s), and a session mode that does not ask. A rule made with it can let agents act without asking for your PIN. Whoever holds the device unlocked has '
    'these rights until you revoke it, and what was changed before that stays. What is only '
    'for this computer stays refused to it.')

