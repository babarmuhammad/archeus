"""Commands for Archeus's own calls (ADR-0021, ADR-0022; p6-design-gate §5).

A call is recorded like INTENT before a spawn: its RouteDecision is committed
before the adapter runs, so a Core that dies mid-call leaves a decision with no
outcome rather than a call nobody knows was made. The outcome is written once,
with the usage row, when the call ends. A call has no Session and no Execution
(ADR-0022): its usage is ledgered against its RouteDecision.
"""

from ..domain import entities, ids
from ..domain.events import new_event
from ..domain.values import Ref
from ..homes import scrub_posix_shape
from ..redact import redact
from . import lifecycle
from .queries import view

#: How a call can end (the outcome's `state`).
OUTCOMES = ('ok', 'gated', 'unavailable', 'model_unavailable', 'timeout', 'failed', 'invalid')
#: the ends of a call that never reached an adapter's process (nothing consumed)
NOT_RUN = ('gated', 'unavailable')
#: the ends after which the adapter answered every attempt: its figures are its own total
ANSWERED = ('ok', 'invalid')
#: the usage figures an adapter may report
FIGURES = ('tokens_in', 'tokens_out', 'cache_read', 'cache_write', 'cost_usd')


def end_call(tx, *, actor, route_decision_id, outcome, usage=None, spawned=True):
    """Write the outcome (once) and, when the call may have run, its usage
    row — one even when nothing was reported (`basis: none`), so no
    consumption hides behind a missing row. A call that failed before its
    adapter spawned is a failure but not a call: no row (`spawned=False`).
    (ADR-0048 D-25.3)"""
    row = tx.get(entities.RouteDecision, route_decision_id)
    if row is None:
        raise lifecycle.NotFound(route_decision_id)
    if row.entity.outcome is not None:
        raise ValueError('route decision %s already has its outcome' % route_decision_id)
    if outcome.get('state') not in OUTCOMES:
        raise ValueError('an own call ends as one of %s' % (OUTCOMES,))
    if outcome.get('reason') is not None:
        reason = outcome['reason'] if isinstance(outcome['reason'], str) else str(outcome['reason'])
        outcome = dict(outcome, reason=redact(scrub_posix_shape(reason)))
    tx.update(entities.RouteDecision, route_decision_id, {'outcome': dict(outcome)},
              actor=actor)
    ran = any((usage or {}).get(k) is not None for k in FIGURES) or (
        spawned and (usage is not None or outcome['state'] not in NOT_RUN))
    if ran and row.entity.subject.kind == 'archeus_call':
        u = {k: usage[k] for k in FIGURES if (usage or {}).get(k) is not None}
        basis = ('none' if not u else
                 'reported_total' if outcome['state'] in ANSWERED else 'partial')
        tx.insert(entities.UsageLedger(id=ids.new_id('usage_ledger'),
                                       route_decision_id=route_decision_id,
                                       account_id=row.entity.account_id,
                                       account_ref=outcome.get('account_ref')
                                       or row.entity.account_ref, basis=basis, **u),
                  actor=actor)
    rd = row.entity
    tx.append(new_event('archeus_call.ended', Ref('route_decision', route_decision_id), actor,
                        payload={'purpose': rd.purpose, 'outcome': dict(outcome),
                                 'usage': dict(usage or {})},
                        workspace=rd.workspace_id or ids.GLOBAL_WORKSPACE,
                        project=rd.project_id))
    return {'route_decision_id': route_decision_id, 'state': outcome['state']}


def decide_provider_terms(tx, *, actor, harness_id, headless, rotation=None, note='',
                          expected_version=None):
    """The user's ADR-0021 answer for one harness. Only a user device may give
    it (the route's `admin` scope; Core's own principal never does)."""
    if actor.kind != 'user_device':
        raise ValueError('only the user answers the provider-terms question')
    if note is not None and not isinstance(note, str):
        raise ValueError('ProviderTerms.note is text')
    row = tx.get(entities.ProviderTerms, harness_id)
    fields = {'headless': headless, 'note': note or ''}
    if rotation is not None:
        fields['rotation'] = rotation
    if row is None:
        lifecycle.check_expected(harness_id, expected_version, None)
        t = entities.ProviderTerms(id=harness_id, **fields)
        tx.insert(t, actor=actor)
    else:
        entities.ProviderTerms(**dict(row.entity.to_dict(), **fields))      # validate
        tx.update(entities.ProviderTerms, harness_id, fields, actor=actor,
                  expected_version=expected_version)
    out = tx.get(entities.ProviderTerms, harness_id)
    tx.append(new_event('provider_terms.decided', Ref('provider_terms', harness_id), actor,
                        payload={'harness_id': harness_id, 'headless': out.entity.headless,
                                 'rotation': out.entity.rotation}))
    return {'provider_terms': view(out)}


def terms(conn):
    """{harness_id: ProviderTerms} for every harness the user has answered for."""
    from ...infra.db import rows
    return {r.entity.id: r.entity for r in rows.where(conn, entities.ProviderTerms)}
