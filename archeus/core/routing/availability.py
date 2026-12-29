"""Why an offer can or cannot run now (ADR-0036 §3): the first rung that fails.

Pure, over what is already recorded. The rungs that depend on the subject
(capability, restriction, partition) stay the router's."""

from . import router


def offer_state(account, tool):
    """{'state', 'reason', 'until'} of one account on one tool. `account` has
    health, limited_until, policy, usage, ledger; `tool` has name, installed,
    served (Archeus can run work on it) and breaker."""
    health, name, policy = account['health'], tool['name'], account['policy']

    def is_(state, reason, until=None):
        return {'state': state, 'reason': reason, 'until': until}

    if policy is None:
        return is_('NOT_CONFIGURED',
                   'This account has no resource rules yet, so Archeus never uses it.')
    if health == 'DISABLED':
        return is_('DISABLED', 'You turned this account off.')
    if not tool['installed']:
        return is_('HARNESS_UNSUPPORTED', '%s is not installed on this computer.' % name)
    if not tool['served']:
        return is_('HARNESS_UNSUPPORTED', 'Archeus cannot run work with %s yet.' % name)
    if health == 'UNVERIFIED':
        return is_('AUTH_REQUIRED', 'The sign-in of this account has not been checked yet.')
    if health == 'UNAUTHENTICATED':
        return is_('AUTH_REQUIRED', 'No sign-in was found for this account.')
    breaker = tool.get('breaker')
    if breaker and breaker['state'] == 'open':
        return is_('HEALTH_CHECK_FAILED', '%s failed to start and is being left alone for now.'
                   % name, breaker['until'])
    if health in ('DEGRADED', 'OPEN'):
        return is_('HEALTH_CHECK_FAILED', 'Recent requests on this account kept failing.')
    if health == 'LIMITED':
        return is_('UNAVAILABLE', 'This account reached its provider limit.',
                   account['limited_until'])
    used, cap = router.worst(account['usage']), router.ceiling(policy, 'archeus_call')
    if used is not None and used >= cap:
        return is_('UNAVAILABLE', 'Its usage is at %g%%, and your rules stop it at %g%%.'
                   % (used, cap))
    why = router._budgets(policy.get('budgets') or {}, account)
    if why:
        return is_('UNAVAILABLE', 'A daily or running limit you set stops it (%s).'
                   % why.replace('_', ' '))
    if used is not None and used >= router.ceiling(policy, 'task'):
        # own calls keep the brain reserve that missions may not touch
        return is_('AVAILABLE', "Its usage is at %g%%: only Archeus's own small calls still run "
                   'here, missions wait.' % used)
    return is_('AVAILABLE', None)
