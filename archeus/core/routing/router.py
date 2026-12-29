"""The resource router (resource-router §5, ADR-0005; p10-design-gate §6).

Pure and deterministic: `route(req, snap)` reads nothing but its two
arguments, both plain JSON, so the same inputs give the same decision and a
recorded decision replays from its own `requirements` and `input_snapshot`.
It answers WHERE an authorised subject runs — never whether it may (P9) and
never runs it (P11). It creates no approval: `ask` is an answer, and the
command that recorded it asks P9's approval machinery.

    candidates  every (harness, account) in the snapshot, sorted by id; a
                harness with no registered account offers its own (`account`
                None, `account_ref` the adapter's), one with none offers nothing
    eliminate   STEPS in order; a candidate stops at the first it fails
    partition   protection before ordering (ADR-0041 §1): a `last_resort`
                survivor is kept out while any `normal` one survives, and
                with none it is only a fallback under its own `fallback`
    order       affinity, preference, priority, tier fit, not near its
                ceiling, id (§5 ordering; cost and latency: no V1 adapter
                reports them, so they are not keys)
    fallback    nothing survived: a candidate stopped only by its ceiling (or
                a DEGRADED account) may run if its account says `fallback:
                allow` or the user approved it; `ask` asks; else blocked (§7)

`req` (the requirements, recorded as the decision's `requirements`):
    subject      archeus_call | task
    purpose      own-call purpose (archeus_call)
    capabilities harness capabilities needed (a task's `capabilities_required`)
    structured_output  True: a schema is asked; native OR prompted satisfies it
    min_model_tier / min_context_window   None: no minimum
    models       {harness_id: model}: the preferred model, in THAT harness's
                 vocabulary; `model_required` makes it a constraint
    effort / effort_required
    preferred / forbidden / required     {harnesses: [], accounts: []}; forbidden also
                 {models: []}: the call then names a model, never a default nobody knows
    project_id, size (S | M | L: the projected bump), policy (task: the P9
    decision's id, outcome and per-item decision and boundary)

`snap` (the decision's `input_snapshot`): harnesses [{id, installed,
capabilities, enforcement, structured_output, efforts, models [{id, tier,
context_window, efforts when the model accepts a narrower set}], exempt, breaker
{state, until, error} when not closed (T-106)}],
isolated_dispatch {broker {harness: [auth_kind]}} (only while PV-20 isolated dispatch
is on), accounts [{id, ref, harness, label, auth_kind,
registered, health, why_not, policy, usage {windows {5h: pct}, resets_at,
age_s}, usage_measures, ledger {tokens_today, cost_today, running, complete
{tokens, cost}}}], terms {harness:
{headless, rotation}}, affinity {harness, account}, approved_fallbacks [key].
Times are strings in UTC (ms, Z): `now` and a breaker's `until`. Each `resets_at`
value is {at, key} (domain/instants.py `ahead`: `at` the instant as written, offset
kept; `key` the same instant in UTC) or None when past or unreadable, which the
builder writes. The router orders and compares by `key` and writes `at`; without
`now` it compares nothing.
"""

TIERS = ('small', 'mid', 'large')
#: effort, lowest first (entities.EFFORTS: the router imports nothing)
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
STEPS = ('installed', 'headless', 'capability', 'model', 'enforcement', 'provider_terms',
         'broker', 'restriction', 'breaker', 'health', 'allocation', 'partition', 'election')
#: health states the router may use (state-machines §9); DEGRADED only by fallback
ROUTABLE = ('AVAILABLE', 'CONSTRAINED')
#: the conservative bump a task adds before it starts, by size (resource-router §4)
PROJECTED = {'S': 1, 'M': 3, 'L': 8}
STALE_S, STALE_PENALTY = 120, 5
#: `near_ceiling` is `ceiling - 15` (state-machines §9, Q471)
NEAR = 15
#: sandbox-expressible boundary keys (resource-router §3; p9-design-gate §14.1)
SANDBOX_KEYS = ('paths',)
_LAST = 10 ** 9                     # the priority of a harness's own account: after every
                                    # registered one, which has a policy that says where


def size_of(estimate):
    """A task's size band from its 1-5 estimate: 1 S, 2-3 M, 4-5 L."""
    return 'S' if estimate <= 1 else 'M' if estimate <= 3 else 'L'


def ceiling(policy, subject):
    """How high the observed window may be when work starts (resource-router §4):
    `allocation - reserve`, less the brain reserve for everything but own calls."""
    eff = policy['allocation_pct'] - policy['reserve_pct']
    return eff if subject == 'archeus_call' else eff - policy['brain_reserve_pct']


def near_from(cap):
    """The usage from which an account counts as near its ceiling *cap*: `NEAR` points
    below it, but never more than half of it, or a small ceiling is near at 0 %."""
    return cap - min(NEAR, cap / 2)


def worst(usage, penalty=True):
    """The fullest window, plus the stale penalty when the reading is old;
    None when no window is known (unknown is never 0)."""
    # NaN fails every comparison, so this drops NaN as well as a negative reading:
    # neither says how full the window is, and a negative one would read as free capacity
    windows = {k: v for k, v in ((usage or {}).get('windows') or {}).items()
               if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0}
    if not windows:
        return None
    w = max(windows.values())
    if penalty and (usage.get('age_s') or 0) > STALE_S:
        w += STALE_PENALTY
    return w


def _rank(tier):
    """An unknown tier counts as the smallest (ADR-0022)."""
    return TIERS.index(tier) if tier in TIERS else 0


def fit(effort, allowed, lower=False):
    """The highest effort of *allowed* at or below *effort* (`lower`: below it),
    or the lowest allowed when none is: effort is relative to the model, so a
    task's is clamped to what the model accepts. `lower` is the one-step lowering
    resource-router §6 gives a CONSTRAINED account; nothing calls it yet."""
    ok = [e for e in EFFORTS if e in allowed]
    top = EFFORTS.index(effort) - lower
    below = [e for e in ok if EFFORTS.index(e) <= top]
    return below[-1] if below else ok[0]


def _ids(d, k):
    return set((d or {}).get(k) or ())


def _key(c):
    return c['account'] or c['account_ref'] or c['harness']


def candidates(snap):
    by_harness = {}
    for a in snap.get('accounts') or ():
        by_harness.setdefault(a['harness'], []).append(a)
    out = []
    for h in sorted(snap.get('harnesses') or (), key=lambda h: h['id']):
        accts = sorted(by_harness.get(h['id']) or [None],
                       key=lambda a: '' if a is None else (a['id'] or a['ref'] or ''))
        for a in accts:
            a = a or {}
            out.append({'harness': h['id'], 'account': a.get('id'), 'account_ref': a.get('ref'),
                        'label': a.get('label') or h['id'],
                        'resource': a.get('id') or h['id'], '_h': h, '_a': a,
                        'model': None, 'effort': None,
                        'structured_output': h.get('structured_output'),
                        'fallback': (a.get('policy') or {}).get('fallback'),
                        'priority': (a.get('policy') or {}).get('priority', _LAST),
                        'usage': None, 'ceiling': None, 'constrained': False,
                        'fallbackable': False, 'eliminated_at_step': None, 'reason': None})
    return out


# ── the elimination steps: each returns a reason, or None to keep ──────────

def _installed(c, req, snap):
    if not c['_h'].get('installed'):
        return 'not installed'
    return None


def _headless(c, req, snap):
    if req['subject'] == 'archeus_call' and 'headless' not in c['_h']['capabilities']:
        return 'does not declare headless (it cannot make a tool-less call)'
    return None


def _capability(c, req, snap):
    h = c['_h']
    missing = sorted(set(req.get('capabilities') or ()) - set(h['capabilities']))
    if missing:
        return 'lacks %s' % ', '.join(missing)
    if req.get('structured_output') and h.get('structured_output') not in ('native', 'prompted'):
        return 'has no structured-output mechanism (neither native nor prompted)'
    return None


def _offers(c):
    """The candidate account's own offers when the snapshot carries them, else
    its harness's (a snapshot recorded before C-22 replays as it was decided)."""
    own = c['_a'].get('models')
    return (c['_h'].get('models') or ()) if own is None else own


def _lowered(c, req, need):
    """Owner 118: a CONSTRAINED account takes the model tier one below the floor, never
    less effort. A model the user named or required, and an escalated retry (owner 123),
    keep the floor."""
    if not need or _rank(need) == 0 or c['_a'].get('health') != 'CONSTRAINED':
        return need
    named = (req.get('models') or {}).get(c['harness'])
    if req.get('escalated_from') or req.get('model_required') or named:
        return need
    return TIERS[_rank(need) - 1]


def _same(a, b):
    """Whether two names may mean one model: without the provider some harnesses put first,
    and with a family alias (`opus`) counted as every model of its family."""
    a, b = a.rsplit('/', 1)[-1], b.rsplit('/', 1)[-1]
    return a in b or b in a


def _model(c, req, snap):
    h = c['_h']
    if c['_a'].get('models') == []:
        # the account's own discovery found nothing it can run: an unknown
        # capability is never an available one (C-22)
        note = c['_a'].get('models_note')
        return 'offers no model it can run%s' % (' (%s)' % note if note else '')
    barred = _ids(req.get('forbidden'), 'models')
    offers = {m['id']: m for m in _offers(c) if not any(_same(m['id'], b) for b in barred)}
    need, ctx = req.get('min_model_tier'), req.get('min_context_window')
    if need and need not in TIERS:
        return 'requirement tier %s is not a known tier' % need
    low = _lowered(c, req, need)
    if low != need:
        c['lowered_to'] = need = low

    def fits(m):
        return (_rank(m.get('tier')) >= _rank(need)
                and (not ctx or (m.get('context_window') or 0) >= ctx))
    want = (req.get('models') or {}).get(h['id'])
    if want and want in offers and fits(offers[want]):
        c['model'] = want
    elif want and req.get('model_required'):
        return 'model %s is not an offer of this account that meets the requirement' % want
    elif need or ctx or barred:
        # smallest tier first; within a tier the adapter's own order (it lists
        # its offers cheapest first), which a stable sort keeps
        # (standing in for a barred model with no floor asked, the smallest tier comes last)
        ok = sorted((m for m in offers.values() if fits(m)), key=lambda m: (
            bool(barred) and not need and _rank(m.get('tier')) == 0, _rank(m.get('tier'))))
        if not ok:
            return 'offers no%s model of tier %s%s' % (
                ' other' if barred else '', need or 'any',
                ' with a %d-token context' % ctx if ctx else '')
        c['model'] = ok[0]['id']
    effort = req.get('effort')
    if effort and effort in EFFORTS and effort in (h.get('efforts') or ()):
        c['effort'] = effort
        # the chosen model may accept fewer levels than its harness does
        stated = set((offers.get(c['model']) or {}).get('efforts') or ())
        allowed = stated & set(h['efforts']) & set(EFFORTS)
        if stated and not allowed:
            # it states levels, and none is one its harness takes: there is nothing to clamp to
            c['effort'] = None
            if req.get('effort_required'):
                return 'model %s accepts none of the efforts of its harness' % c['model']
        elif allowed and effort in EFFORTS:
            c['effort'] = fit(effort, allowed)
            if c['effort'] != effort and req.get('effort_required'):
                return 'model %s does not accept effort %s' % (c['model'], effort)
    elif effort and req.get('effort_required'):
        return 'does not accept effort %s' % effort
    return None


def _enforcement(c, req, snap):
    if req['subject'] != 'task':
        return None             # an own call is read-only by construction (ADR-0022)
    items = (req.get('policy') or {}).get('items') or ()
    mode = c['_h'].get('enforcement')
    if mode == 'hook':
        return None
    for i in items:
        d = i['decision']
        if d == 'ALLOW':
            continue
        bs = i['boundary']
        parts = bs if isinstance(bs, list) else [bs]
        # an absent entry holds nothing, but a list of only absent entries is no boundary (as None is not)
        if mode == 'sandbox' and d == 'ALLOW_WITHIN_BOUNDARY' and (any(parts) or bs == []) \
                and all(set(b) <= set(SANDBOX_KEYS) for b in parts if b):
            continue
        return 'cannot enforce %s %s (enforcement: %s)' % (d, i['class'], mode)
    return None


def _terms(c, req, snap):
    h, a = c['_h'], c['_a']
    if h.get('exempt'):
        return None
    t = (snap.get('terms') or {}).get(h['id']) or {}
    if t.get('headless', 'unknown') != 'permitted':
        return ('provider terms %s (ADR-0021): no real call until you permit automated '
                'headless use' % t.get('headless', 'unknown'))
    if _registered(a) and a.get('auth_kind') == 'subscription_oauth' \
            and t.get('rotation', 'unknown') != 'permitted':
        subs = [x for x in snap.get('accounts') or ()
                if x['harness'] == h['id'] and _registered(x)
                and x.get('auth_kind') == 'subscription_oauth']
        first = min(subs, key=lambda x: ((x.get('policy') or {}).get('priority', _LAST), x['id']))
        if first['id'] != a['id']:
            return ('rotation across %s subscriptions is not permitted (ADR-0021): only %s '
                    'is used' % (h['id'], first['id']))
    return None


def _broker(c, req, snap):
    """PV-20 (PV20-08 §1): while isolated dispatch is on, the snapshot names which
    account kinds of each harness reach their model through the provider broker, and a
    task runs nowhere else. A snapshot without it (dispatch off) filters nothing."""
    gate = snap.get('isolated_dispatch')
    if not gate or req['subject'] != 'task':
        return None
    kinds = (gate.get('broker') or {}).get(c['_h']['id']) or ()
    if c['_a'].get('auth_kind') in kinds:
        return None
    return ('cannot run isolated: %s reaches its model through the broker only with %s'
            % (c['_h']['id'], ' or '.join(kinds) + ' accounts' if kinds else 'no account'))


def _restriction(c, req, snap):
    for kind, what in (('required', 'is not the one you required'),
                       ('forbidden', 'is forbidden for this work')):
        hs, accs = _ids(req.get(kind), 'harnesses'), _ids(req.get(kind), 'accounts')
        # an unregistered account (a harness's own) is named by its ref (P13:
        # the review call forbids the accounts that executed the work)
        hit_h = c['harness'] in hs
        hit_a = c['account'] in accs or (c['account'] is None and c['account_ref'] in accs)
        if kind == 'required' and ((hs and not hit_h) or (accs and not hit_a)):
            return what
        if kind == 'forbidden' and (hit_h or hit_a):
            return what
    p = c['_a'].get('policy') or {}
    project = req.get('project_id')
    if project in (p.get('project_deny') or ()):
        return 'excluded for project %s by your resource rules' % project
    if p.get('project_allow') and project not in p['project_allow']:
        return 'reserved for other projects by your resource rules'
    if p.get('consumption') == 'explicit_only' and not _named(c, req):
        return 'used only when you name it (explicit_only)'
    return None


def _named(c, req):
    """The work names this account: a mission's preference or a requirement,
    which only a user device sets (ADR-0041 §1: the lift of a class, for that
    work only). An own call names none, so it never lifts one, and neither does
    a preference a conversation added (`conversational`, ADR-0042 §3: it orders,
    it makes nothing eligible)."""
    return c['account'] is not None and c['account'] in (
        (_ids(req.get('preferred'), 'accounts') - _ids(req.get('conversational'), 'accounts'))
        | _ids(req.get('required'), 'accounts'))


def _last_resort(c, req):
    return ((c['_a'].get('policy') or {}).get('consumption') == 'last_resort'
            and not _named(c, req))


def _breaker(c, req, snap):
    """O7 (T-106): a harness whose breaker is open is not a candidate; half-open
    lets this one task try."""
    b = c['_h'].get('breaker')
    if b and str(b['state']).casefold() == 'open':
        return 'cannot start: %s' % (b.get('error') or 'no reason recorded')
    return None


def _health(c, req, snap):
    a = c['_a']
    if not a:
        return 'no account to run on'
    if not _registered(a):
        return a.get('why_not') or None
    if a['health'] not in ROUTABLE:
        raw = worst(a.get('usage'), penalty=False)
        c['fallbackable'] = a['health'] == 'DEGRADED' and not (raw is not None and raw >= 100)
        return 'account is %s' % a['health']
    raw = worst(a.get('usage'), penalty=False)
    if raw is not None and raw >= 100:
        return 'a usage window is exhausted (%g%%)' % raw
    return None


def _registered(a):
    """A missing `registered` counts as registered, so the stricter checks apply; no account
    (a harness's own, an empty candidate) is not."""
    return bool(a) and a.get('registered', True)


def _allocation(c, req, snap):
    a = c['_a']
    if not _registered(a):
        return None             # no ResourcePolicy: its harness governs its own account
    p, usage = a['policy'], a.get('usage')
    if not isinstance(p.get('allocation_pct'), (int, float)):
        return 'allocation_pct is not a number'
    c['ceiling'] = cap = ceiling(p, req['subject'])
    w = worst(usage)
    budgets = p.get('budgets') or {}
    if w is not None:
        c['usage'] = w
        bump = PROJECTED.get(str(req.get('size') or '').upper(), 0)
        c['constrained'] = w >= near_from(cap)
        if w + bump >= cap:
            c['fallbackable'] = True
            return '%s at %g%%%s is not under its %g%% ceiling for %s' % (
                'usage' if not usage.get('age_s') or usage['age_s'] <= STALE_S
                else 'stale usage (+%d)' % STALE_PENALTY, w,
                ' (+%d projected)' % bump if bump else '', cap,
                'own calls' if req['subject'] == 'archeus_call' else 'tasks')
    # budgets are enforced whenever set, a window or not (ADR-0041 §3)
    why = _budgets(budgets, a)
    # a failed read is never 0%: a window-less account is fallback-only whatever its budget (Q112)
    if w is None:
        c['fallbackable'] = True
        return why or ('no readable usage window and no budget: used only as a fallback'
                       if not budgets else 'no readable usage window: used only as a fallback')
    if why is not None:
        c['fallbackable'] = True
    return why


#: each budget's figure in the ledger the snapshot carries
_LEDGER = {'tokens_per_day': 'tokens_today', 'cost_per_day': 'cost_today',
           'concurrency': 'running'}
#: the usage measure each budget is evaluated on (ADR-0048 D-25.3): a budget on
#: one the account's adapter does not declare is refused at write and
#: unevaluable here; `concurrency` is Core's own count and needs none
BUDGET_MEASURES = {'tokens_per_day': 'tokens', 'cost_per_day': 'cost', 'concurrency': None}


def _budgets(budgets, a):
    """Why a budget stops the account, or None (ADR-0048 §3). Reached when the
    known amount reaches it; otherwise unevaluable when its measure is one the
    account does not report or its ledger is incomplete: unknown is never 0.
    `concurrency` is Core's own count, never unknown."""
    led, done = a['ledger'], a['ledger'].get('complete') or {}
    declared = a.get('usage_measures')      # None: a snapshot recorded before AP-1
    over, unknown, bad = [], [], []
    for k in sorted(budgets):
        if k not in _LEDGER:          # a hand-edited or older stored policy: report, never raise
            bad.append(k)
            continue
        v = budgets[k]
        if v != v or abs(v) == float('inf') or led[_LEDGER[k]] >= v:
            over.append(k)
            continue
        m = BUDGET_MEASURES[k]
        if m is not None and (not done.get(m, True)
                              or (declared is not None and m not in declared)):
            unknown.append(k)
    if over:
        return 'budget reached: %s' % ', '.join(over)
    if bad:
        return 'budget key not known to this build: %s' % ', '.join(bad)
    if unknown:
        return ('budget %s cannot be evaluated: usage partly unreported'
                % ', '.join(unknown))
    return None


_STEP = {'installed': _installed, 'headless': _headless, 'capability': _capability,
         'model': _model, 'enforcement': _enforcement, 'provider_terms': _terms,
         'broker': _broker, 'restriction': _restriction, 'breaker': _breaker,
         'health': _health, 'allocation': _allocation}


def order_key(c, req, snap):
    """The ordering (resource-router §5), smallest first."""
    aff = snap.get('affinity') or {}
    affine = bool(aff) and (c['harness'], _key(c)) == (aff.get('harness'), aff.get('account'))
    pref = (c['account'] in _ids(req.get('preferred'), 'accounts')
            or c['harness'] in _ids(req.get('preferred'), 'harnesses'))
    tier = next((m.get('tier') for m in _offers(c) if m['id'] == c['model']), None)
    return (0 if affine else 1, 0 if pref else 1, c['priority'],
            _rank(tier) if c['model'] else 0, 1 if c['constrained'] else 0, c['resource'])


_WHY = ('this mission was already running there', 'it is your preferred choice',
        None, 'it has the smallest model that meets the tier', 'it is not near its ceiling',
        'it comes first by id among equals')


def _why(win, rest, req, snap):
    if win['account'] is not None:
        head = 'it is your priority-%d account' % win['priority']
    else:
        head = "it is %s's own account" % win['harness']
    if rest:
        k, o = order_key(win, req, snap), order_key(rest[0], req, snap)
        i = next((i for i in range(len(k)) if k[i] != o[i]), None)
        if i is not None and _WHY[i]:
            return '%s, and %s' % (head, _WHY[i])
    return head


def _resets(account):
    """The 5-hour reset values of a candidate's account that are still ahead (a feed's
    mapping, else none): {at, key} each."""
    rs = (account.get('usage') or {}).get('resets_at')
    return [r for r in rs.values() if r] if isinstance(rs, dict) else []


def route(req, snap):
    """The decision for *req* on *snap* (both JSON): a dict with `result`
    (selected | fallback | ask | blocked), the chosen resource and every
    candidate with the step that stopped it."""
    cands = candidates(snap)
    live = list(cands)
    for step in STEPS[:STEPS.index('partition')]:
        keep = []
        for c in live:
            why = _STEP[step](c, req, snap)
            if why is None:
                keep.append(c)
            else:
                c['eliminated_at_step'], c['reason'] = step, why
        live = keep
    # protection before any ordering key (ADR-0041 §1): affinity, preference and
    # priority never reach a last-resort account while a normal one survives
    normal = [c for c in live if not _last_resort(c, req)]
    for c in live:
        if _last_resort(c, req):
            c['eliminated_at_step'] = 'partition'
            if normal:
                c['reason'] = 'a last-resort account, not used while a normal one can run'
            else:
                c['fallbackable'] = True
                c['reason'] = 'a last-resort account, used only as a fallback'
    ordered = sorted(normal, key=lambda c: order_key(c, req, snap))
    result, win, why = 'selected', None, None
    if ordered:
        win = ordered[0]
        why = _why(win, ordered[1:], req, snap)
        for c in ordered[1:]:
            c['eliminated_at_step'], c['reason'] = 'election', 'ranked below %s' % win['resource']
    else:
        # the partition holds among fallbacks too: a normal account first
        fb = sorted((c for c in cands if c['fallbackable']),
                    key=lambda c: (_last_resort(c, req), order_key(c, req, snap)))
        approved = set(snap.get('approved_fallbacks') or ())
        pick = (next((c for c in fb if _key(c) in approved), None)
                or next((c for c in fb if c['fallback'] == 'allow'), None))
        if pick is not None:
            result, win = 'fallback', pick
            why = ('you approved running it there' if _key(pick) in approved
                   else 'its policy allows fallback') + ' (%s)' % pick['reason']
        else:
            ask = next((c for c in fb if c['fallback'] == 'ask'), None)
            result, win = ('ask', ask) if ask is not None else ('blocked', None)
    # the waits are the snapshot's {at, key} (domain/instants.py, T-106 r2): one with a
    # key after the snapshot's `now` is a wait; a past or unreadable one is never one.
    # Ordering and the check use the UTC key, so readings in any zone compare by instant
    # (T-106 r8); `at` is what the decision writes. Without `now` nothing is compared
    now = snap.get('now')
    waits = [r for c in cands if c['eliminated_at_step'] in ('health', 'allocation')
             for r in _resets(c['_a'])]
    waits += [{'at': u, 'key': u} for c in cands if c['eliminated_at_step'] == 'breaker'
              for u in [c['_h']['breaker']['until']] if u]
    waits = [w for w in waits if now is None or w['key'] > now]
    public = [{k: v for k, v in c.items() if not k.startswith('_')} for c in cands]
    return {
        'result': result,
        'selected': win['resource'] if win is not None and result != 'ask' else None,
        'harness_id': win and win['harness'], 'account_id': win and win['account'],
        'account_ref': win and win['account_ref'], 'model': win and win['model'],
        'effort': win and win['effort'], 'label': win and win['label'],
        'why': why, 'candidates': public,
        # what it fell back FROM: every candidate stopped only by availability
        'fallback_from': [c['resource'] for c in cands if c is not win
                          and c['eliminated_at_step'] in ('health', 'allocation')]
        if result in ('fallback', 'ask') else [],
        'unblock_at': min(waits, key=lambda w: w['key'])['at']
        if waits and result == 'blocked' else None}


def explain(d, req):
    """The explanation, generated from the record (resource-router §8)."""
    others = ['%s — %s' % (c['label'], c['reason']) for c in d['candidates']
              if c['reason'] and c['resource'] != (d['account_id'] or d['harness_id'])]
    win = next((c for c in d['candidates'] if c['harness'] == d['harness_id']
                and c['resource'] == (d['account_id'] or d['harness_id'])), None)
    use = ''
    if win is not None and win['usage'] is not None:
        use = ', at %g%% of its window against a %g%% ceiling' % (win['usage'], win['ceiling'])
    what = '%s (%s, %s)' % (d['label'], d['harness_id'], d['model'] or 'its default model') \
        if d['harness_id'] else None
    if d['result'] == 'selected':
        head = 'I used %s because %s%s.' % (what, d['why'], use)
    elif d['result'] == 'fallback':
        head = 'I fell back to %s because nothing preferred could run and %s.' % (what, d['why'])
    elif d['result'] == 'ask':
        head = ('Nothing could run within its limits; %s may be used only if you approve '
                'it.' % what)
    else:
        head = 'Nothing could run this%s.' % (
            ' until %s' % d['unblock_at'] if d['unblock_at'] else '')
    if win is not None and win.get('lowered_to'):
        head += ' Its model tier was lowered to %s: the account is CONSTRAINED.' % win['lowered_to']
    if req.get('escalated_from'):
        head += (' This retry goes one tier up, to %s, after a failed %s-tier verification.'
                 % (req['min_model_tier'], req['escalated_from']))
    return head + ('' if not others else ' Not used: ' + '; '.join(others) + '.')


def replay(decision):
    """Route a recorded decision again from its own record: equal when nothing
    but the record decided it."""
    return route(decision['requirements'], decision['input_snapshot'])
