"""Whether an attempt keeps the session of the attempt before it (ADR-0055 clauses 3 and 4),
and the words a person reads for the answer.

Pure: no I/O, no clock. `decide` reads facts Core gathered (`executions.session_facts`).
A fact that is unknown does not hold its condition, so the attempt starts fresh.
"""

#: ADR-0055: starting points, not measurements
MAX_PRESSURE, WARM_S = 0.5, 300

KEPT = ('Kept the session of the attempt before: its first correction after a failed check, '
        'with the same tool, account, model and settings, while the session is small and recent.')

#: (condition, why the session was not kept, whether it holds), judged in this order
_FRESH = (
    ('session_handover', 'it starts from the hand-over of the session you chose',
     lambda f: f.get('handover')),
    ('policy_from_session', 'this mission is set to start from an earlier session, '
     'so none is kept', lambda f: f['policy'] == 'from_session'),
    ('policy_new', 'this mission is set to always start a new session',
     lambda f: f['policy'] != 'auto'),
    ('verifier', 'a task that checks work starts without the history of earlier work',
     lambda f: f['verifier']),
    ('first_attempt', 'this is the first attempt of this task',
     lambda f: not f['previous']),
    ('handed_off', 'it continues a hand-off', lambda f: f['handed_off']),
    ('resume_failed', 'the kept session could not be resumed', lambda f: f['resume_failed']),
    ('not_ended_normally', 'the attempt before did not end normally',
     lambda f: not f['ended_ok']),
    ('no_failed_check', 'no check of the attempt before failed',
     lambda f: not f['previous_failed']),
    ('second_correction', 'the task has already had one correction',
     lambda f: f['failed_attempts'] != 1),
    ('isolated', 'an isolated attempt cannot open an earlier session',
     lambda f: f['isolated'] or f['previous_isolated'] is not False),
    ('harness_changed', 'the tool changed', lambda f: _unsure(f['harness'])),
    # for the account, the model and the effort None is a value: "the tool's own"
    ('account_changed', 'the account or its folder changed, or is not known',
     lambda f: _differs(f['account']) or _unsure(f['home'])),
    ('model_unknown', 'which model answered was not observed',
     lambda f: not f['served_known']),
    ('model_changed', 'the model changed, or the one served was not the one asked for',
     lambda f: _differs(f['model']) or f['served_other']),
    ('effort_changed', 'the effort changed', lambda f: _differs(f['effort'])),
    ('permission_changed', 'what the tool may load or do changed, or is not fully known',
     lambda f: _unsure(f['permission'])),
    ('folder_changed', 'the working folder is another one',
     lambda f: _unsure(f['folder'])),
    ('pressure_unknown', 'how full the session is was not measured',
     lambda f: f['pressure'] is None),
    ('pressure_high', 'the session is already half full or more',
     lambda f: f['pressure'] >= MAX_PRESSURE),
    ('age_unknown', 'how long ago the attempt before ended is not known',
     lambda f: f['age_s'] is None or f['age_s'] < 0),
    ('cache_cold', 'the attempt before ended five minutes ago or more',
     lambda f: f['age_s'] >= WARM_S),
    ('cannot_resume', 'the tool cannot resume a session', lambda f: not f['can_resume']),
    ('no_session', 'the attempt before reported no session', lambda f: not f['session']),
    ('session_deleted', 'the conversation was deleted', lambda f: f['deleted']),
    ('session_in_use', 'the session is already in use elsewhere', lambda f: f['held']),
)
WHY = {name: why for name, why, _test in _FRESH}


def _differs(pair):
    return pair[0] != pair[1]


def _unsure(pair):
    """Changed, or not known on one side: for these None is not a value."""
    return None in pair or _differs(pair)


def decide(facts):
    """(kept, condition): the first condition that does not hold, else kept."""
    for name, _why, fails in _FRESH:
        if fails(facts):
            return False, name
    return True, 'first_correction'


def served_other(asked, served):
    """Whether *served* is known not to be the *asked* model. Claude Code is asked by an
    alias ('opus') and reports a full id, so the alias has only to appear in the id."""
    if not asked or not served:
        return False
    return asked.split('[')[0].lower() not in served.lower()


def words(choice):
    if choice['kept']:
        return KEPT
    return 'Fresh session: %s.' % WHY.get(choice['condition'], choice['condition'])
