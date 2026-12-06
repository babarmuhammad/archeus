"""T-151 G3: whether a chat forbid blocks work. The router decides who is
eligible (its restriction step, not a second rule); live work says who runs
now. Kept out of conversation.py, which the intent-path boundary test bans from
importing the router."""

from ..domain import entities
from ..routing import router as R


def _eligible_left(tx, m, lists):
    """Is an account left that the mission may use? The router's restriction
    step decides it (forbidden lists, explicit_only unless named by a user
    device), so chat and routing never disagree."""
    req = {'forbidden': {'accounts': lists['forbidden_accounts'],
                         'harnesses': lists['forbidden_harnesses']},
           'preferred': {'accounts': lists['preferred_accounts']},
           'conversational': {'accounts': [d['id'] for d in
                                           (m.resource_preferences or {}).get('directives') or ()
                                           if d['key'] == 'preferred_accounts']},
           'project_id': m.project_id}
    for a in tx.where(entities.Account):
        got = tx.where(entities.ResourcePolicy, account_id=a.entity.id)
        c = {'harness': a.entity.harness_id, 'account': a.entity.id, 'account_ref': None,
             '_a': {'policy': got[0].entity.to_dict() if got else {}}}
        if R._restriction(c, req, {}) is None:
            return True
    return False


def blocks_work(tx, m, forbid, proposed):
    """Why a forbid blocks work (words), or None: a live execution of the mission
    runs on an account it names, or no account is left for the mission
    (ponytail: the router's health and breaker steps are not re-run here)."""
    if not _eligible_left(tx, m, proposed):
        return 'no account the mission may use would be left'
    from .live import live_work
    used = {w['account_id'] for w in live_work(tx.conn)
            if w['kind'] == 'execution' and w['mission_id'] == m.id}
    if any(r['kind'] == 'account' and r['id'] in used for r in forbid):
        return 'a live execution of this mission runs on it'
    return None


