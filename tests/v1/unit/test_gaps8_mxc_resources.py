"""T-1347: the highest-risk uncovered branches of `archeus/node/mxc_resources.py` 84-131
(the MXC resource record keeps planned, applied and observed facts apart), at the source tip
6b1a30b8 of round eleven. In this checkout the slice is lines 86-133: `_sids`, `_grant_dicts`,
`_record` and `build_record`. The card numbers every line two lower than this checkout, so both
are quoted below (card line, then checkout line).

Selected probes, ranked denial and fail-closed first, then boundaries, then error paths. Each
names the source branch whose removal or inversion its assertion catches:

  1 `build_record` 114-116 and 124-127   an observed stamp that only COMPARES equal to the
     (116-118, 126-129)                  execution stamp (41.0, 900.0, '41', 0) is refused by
                                        `_stamp`, never read as a match
  2 `build_record` 124-127 (126-129)     a wrong observed pid is refused before the observed
                                        create time, so the process mismatch is never masked
  3 `build_record` 119-120 (121-122)     an access class only the observation invents refuses
                                        the whole record instead of becoming the effective one
  4 `build_record` 110 (112)             applied grants go through `_grants` before a single
                                        observed fact is read
  5 `build_record` 106-109 (108-111)     planned grants are validated on their own, under the
                                        'requested grants' label, never under the applied one
  6 `build_record` 106-109 and 110 (108-112) the caller cannot reshape either requested layer
                                        after the record was built: `_fields` and `_grants`
                                        copy at the call site
  7 `build_record` 123 (125)             a SID appended to the caller's own list after the
                                        build never joins the record, `_sids` returns a copy
  8 `build_record` 117-122 (119-124)     an observed backend, tier or workload identity that is
                                        not usable text (None, int, bytes, empty) is refused
  9 `build_record` 106-110 and 119-120   a tuple of grants is accepted, sorted and
     (108-112, 121-122)                  entry-checked like a list, at all three layers
 10 `build_record` 101 and 104-105       the execution id is text-checked before the layers are
     (103 and 106-107)                   even compared, so a record is never separated on facts
                                        whose owner cannot be quoted

Round-ten probes retained in this same file (they still decide branches the rest of the suite
does not, and nothing here repeats them): applied and observed as one object refused before the
observation is read (104/106), the execution id before the process stamps (101/103), an observed
pid or create time given as a bool (114, 116/116, 118), a capability SID tuple kept and an empty
list read as none (85-87/87-89), applied grants validated with no observation (110/112), the
applied layer staying apart with no observation (112-113/113-114), planned grants validated
through `_grants` (106-109/108-111), observed effective grants through `_grants` (118-120/
121-122) and the observed backend and workload identity text-checked (117-122/119-124).

Pure data: every host fact is an argument, and no Windows API, process, file or network call is
involved; the autouse fixture below makes a process call an observable failure.
"""

import pytest

from archeus.node import mxc_resources as resources

SID = 'S-1-15-3-1'
SECOND_SID = 'S-1-15-3-2'
OWNER = 'S-1-15-2-999999'
BACKEND = 'processcontainer'
TIER = 'base-container'
PAIRS = (('toolchain', 'ro'), ('workspace', 'rw'))
QUIET = (('toolchain', 'ro'), ('workspace', 'ro'))


def grants(*pairs):
    return [{'resource': resource, 'access': access} for resource, access in pairs]


def observed(**changes):
    facts = {'pid': 41, 'create_time': 900, 'backend': BACKEND, 'tier': TIER,
             'effective_grants': grants(*PAIRS), 'workload_identity': OWNER,
             'capability_sids': [SID]}
    facts.update(changes)
    return facts


def planned(**changes):
    facts = {'backend': BACKEND, 'tier': TIER, 'grants': grants(*PAIRS)}
    facts.update(changes)
    return facts


def build(**changes):
    args = {'execution_id': 'exec-1', 'pid': 41, 'create_time': 900,
            'planned': planned(), 'applied': grants(*PAIRS), 'observed': observed()}
    args.update(changes)
    return resources.build_record(**args)


@pytest.fixture(autouse=True)
def no_privileged_side_effects(monkeypatch):
    """Building a record reads arguments only: no process, no shell, no Windows API."""
    import os
    import subprocess

    def refuse(*args, **kwargs):
        raise AssertionError('build_record must never reach the host')

    for name in ('Popen', 'run', 'call'):
        monkeypatch.setattr(subprocess, name, refuse)
    for name in ('system', 'spawnl', 'startfile'):
        if hasattr(os, name):
            monkeypatch.setattr(os, name, refuse)


# ── round eleven, probe 1: an observed stamp that only compares equal (116-118, 126-129) ──

@pytest.mark.parametrize('value', [41.0, '41', 0, -5, None],
                         ids=['float-equal', 'text', 'zero', 'negative', 'none'])
def test_an_observed_pid_that_only_compares_equal_to_the_execution_pid_is_refused(value):
    # Catches: dropping `_stamp(facts['pid'], ...)` (116) and comparing the raw fact at 126.
    # 41.0 == 41 is then True, so another process could be reported as the execution itself.
    with pytest.raises(resources.ResourceRecordError, match='invalid observed pid'):
        build(observed=observed(pid=value))


@pytest.mark.parametrize('value', [900.0, '900', 0, -5, None],
                         ids=['float-equal', 'text', 'zero', 'negative', 'none'])
def test_an_observed_create_time_that_only_compares_equal_is_refused(value):
    # Catches: dropping `_stamp(facts['create_time'], ...)` (117-118). 900.0 == 900 passes the
    # match at 128-129 and the float then travels in the separation key forever.
    with pytest.raises(resources.ResourceRecordError, match='invalid observed create time'):
        build(observed=observed(create_time=value))


# ── round eleven, probe 2: the pid is refused before the create time (126-129) ──

def test_a_wrong_observed_pid_is_refused_before_the_observed_create_time():
    # Catches: swapping the two checks at 126-129, or folding them into one condition that
    # reports only the create time: the process identity is the half that separates executions.
    with pytest.raises(resources.ResourceRecordError,
                       match='observed pid is not the execution process'):
        build(observed=observed(pid=42, create_time=901))
    matched = build(pid=42, create_time=901, observed=observed(pid=42, create_time=901))
    assert resources.separation_key(matched) == ('exec-1', 42, 901)
    assert resources.separation_problems([matched]) == []


# ── round eleven, probe 3: the observation cannot invent an access class (121-122) ──

@pytest.mark.parametrize('access', ['readwrite', 'RW', 'rwx', 'all'],
                         ids=['word', 'upper', 'extra', 'wildcard'])
def test_an_access_class_only_the_observation_invents_refuses_the_record(access):
    # Catches: loosening `_grants(facts['effective_grants'], ...)` (121-122), for example by
    # defaulting an unknown class to the closest known one, which would publish a write access
    # that neither the plan nor Core ever granted.
    seen = grants(('workspace', access), ('toolchain', 'ro'))
    with pytest.raises(resources.ResourceRecordError,
                       match='unknown grant access %s' % access):
        build(observed=observed(effective_grants=seen))


# ── round eleven, probe 4: applied grants are checked before the observation (112) ──

def test_applied_grants_are_checked_before_an_observation_of_another_process_is_read():
    # Catches: moving `_grants(applied, 'applied grants')` (112) below the observation block
    # (114-129), which would let a record be refused for a process mismatch while its applied
    # layer was still an unvalidated string.
    with pytest.raises(resources.ResourceRecordError,
                       match='applied grants must be a list of grants'):
        build(applied='workspace', observed=observed(pid=42, create_time=901))


# ── round eleven, probe 5: planned grants carry their own label (108-111) ──

@pytest.mark.parametrize('value', ['workspace', b'workspace', {'workspace': 'rw'},
                                   None, 7, {('workspace', 'rw')}],
                         ids=['str', 'bytes', 'dict', 'none', 'int', 'set'])
def test_planned_grants_that_are_not_a_list_refuse_under_the_requested_label(value):
    # Catches: reading planned['grants'] without validating it (111), or reusing the applied
    # validation for both layers: the label is what proves the request is checked on its own.
    with pytest.raises(resources.ResourceRecordError,
                       match='requested grants must be a list of grants'):
        build(planned=planned(grants=value))


# ── round eleven, probe 6: the caller keeps no handle on a built layer (108-112) ──

def test_the_caller_cannot_reshape_either_requested_layer_after_the_record_was_built():
    # Catches: `_fields(planned, ...)` (108) returning the caller's dict, or `_grants` (111-112)
    # handing back the caller's container: flipping ro to rw afterwards would report a write
    # grant that was never validated, with the frozen record still claiming the match was made.
    policy_grants = grants(('toolchain', 'ro'), ('workspace', 'ro'))
    applied_grants = grants(('toolchain', 'ro'), ('workspace', 'ro'))
    policy = {'backend': BACKEND, 'tier': TIER, 'grants': policy_grants}
    record = build(planned=policy, applied=applied_grants, observed=None)
    for entry in policy_grants + applied_grants:
        entry['access'] = 'rw'
    policy_grants.append({'resource': 'secret', 'access': 'rw'})
    applied_grants.append({'resource': 'secret', 'access': 'rw'})
    policy['grants'] = grants(('secret', 'rw'))
    assert record.requested_grants == QUIET
    assert record.applied_grants == QUIET
    assert resources.requested_policy(record)['grants'] == grants(*QUIET)
    assert resources.observed_matches_requested(record) == ['observation missing']


# ── round eleven, probe 7: the caller's SID list is copied at the build (125) ──

def test_a_sid_appended_to_the_owners_own_list_after_the_build_never_joins_the_record():
    # Catches: `_sids(facts['capability_sids'])` (125) storing the caller's list instead of a
    # fresh sorted tuple. Capability SIDs are the write-privilege evidence, so an entry that
    # arrives after the record was checked must not appear in the effective policy.
    sids = [SID]
    record = build(observed=observed(capability_sids=sids))
    sids.append(SECOND_SID)
    assert record.observed.capability_sids == (SID,)
    assert resources.effective_policy(record)['capability_sids'] == [SID]


# ── round eleven, probe 8: observed identity fields must be usable text (119-124) ──

@pytest.mark.parametrize('field, value, label', [
    ('backend', None, 'observed backend'),
    ('backend', b'processcontainer', 'observed backend'),
    ('backend', 7, 'observed backend'),
    ('tier', '', 'observed tier'),
    ('tier', None, 'observed tier'),
    ('workload_identity', b'S-1-15-2-999999', 'workload identity'),
    ('workload_identity', 0, 'workload identity'),
])
def test_an_observed_identity_that_is_not_usable_text_is_refused(field, value, label):
    # Catches: `_text(facts['backend'], ...)`, `_text(facts['tier'], ...)` and
    # `_text(facts['workload_identity'], ...)` (119-124) replaced by str(value), which would
    # quote bytes(b'\x00') or None into the separation and mismatch messages.
    with pytest.raises(resources.ResourceRecordError, match='invalid ' + label):
        build(observed=observed(**{field: value}))


# ── round eleven, probe 9: a tuple of grants is a grant list like any other (108-122) ──

def test_a_tuple_of_grants_is_accepted_sorted_and_entry_checked_like_a_list():
    # Catches: `_grants` (111, 112, 121) accepting only a list, which would refuse a caller that
    # hands over an immutable fact list, and loosening the entry check inside the tuple branch.
    wanted = ({'resource': 'workspace', 'access': 'rw'},
              {'resource': 'toolchain', 'access': 'ro'})
    record = build(planned=planned(grants=wanted), applied=wanted,
                   observed=observed(effective_grants=wanted))
    assert record.requested_grants == PAIRS
    assert record.applied_grants == PAIRS
    assert record.observed.effective_grants == PAIRS
    with pytest.raises(resources.ResourceRecordError, match='grant must hold exactly'):
        build(applied=(('workspace', 'rw'),))


# ── round eleven, probe 10: the id is quoted before the layers are compared (102-103) ──

def test_the_execution_id_is_refused_before_the_fact_layers_are_even_compared():
    # Catches: moving `_text(execution_id, 'execution ID')` (103) below the identity check
    # (106-107) or the stamp checks (104-105). The owner of a separation problem has to be
    # quotable, and no layer comparison may decide the fate of an unusable identifier.
    shared = planned()
    with pytest.raises(resources.ResourceRecordError, match='invalid execution ID'):
        resources.build_record(execution_id='exec-1 ', pid=0, create_time=0,
                               planned=shared, applied=shared, observed=shared)


# ── round ten retained: one object for two layers is refused before anything is read (106) ──

def test_applied_and_observed_as_one_object_refuse_before_the_observation_is_read():
    shared = []
    with pytest.raises(resources.ResourceRecordError, match='facts are separate'):
        resources.build_record(execution_id='exec-1', pid=41, create_time=900,
                               planned=planned(), applied=shared, observed=shared)


# ── round ten retained: the execution id is checked before the process stamps (103) ──

def test_the_execution_id_is_checked_before_the_process_stamps():
    with pytest.raises(resources.ResourceRecordError, match='invalid execution ID'):
        resources.build_record(execution_id='', pid=0, create_time=0,
                               planned=planned(), applied=grants(*PAIRS),
                               observed=observed())


# ── round ten retained: an observed pid is an integer before it is compared (116) ──

def test_an_observed_pid_that_is_a_bool_is_refused_as_invalid_not_as_a_mismatch():
    # True == 1, so without the integer check this observation would match pid 1
    with pytest.raises(resources.ResourceRecordError, match='invalid observed pid'):
        build(pid=1, create_time=900, observed=observed(pid=True))


# ── round ten retained: an observed create time is an integer before it is compared (117-118) ──

def test_an_observed_create_time_that_is_a_bool_is_refused_as_invalid():
    with pytest.raises(resources.ResourceRecordError, match='invalid observed create time'):
        build(create_time=1, observed=observed(create_time=True))


# ── round ten retained: capability SIDs as a tuple, and none as an empty list (87-89) ──

def test_capability_sids_given_as_a_tuple_are_kept_and_none_is_empty():
    record = build(observed=observed(capability_sids=(SID,)))
    assert record.observed.capability_sids == (SID,)
    assert build(observed=observed(capability_sids=[])).observed.capability_sids == ()


# ── round ten retained: applied grants are validated even with no observation (112) ──

def test_applied_grants_are_validated_when_nothing_is_observed():
    with pytest.raises(resources.ResourceRecordError, match='applied grants must be a list'):
        build(applied='workspace', observed=None)


# ── round ten retained: with no observation, applied grants stay their own fact (113-114) ──

def test_with_no_observation_the_applied_grants_stay_apart_from_the_request():
    applied = grants(('toolchain', 'ro'))
    record = build(applied=applied, observed=None)
    assert record.observed is None
    assert record.requested_grants == PAIRS
    assert record.applied_grants == (('toolchain', 'ro'),)


# ── round ten retained: planned grants are validated through `_grants` (108-111) ──

def test_a_planned_grant_with_an_unknown_access_refuses_as_a_requested_one():
    policy = planned(grants=grants(('workspace', 'write')))
    with pytest.raises(resources.ResourceRecordError, match='unknown grant access write'):
        build(planned=policy)


# ── round ten retained: observed effective grants are validated through `_grants` (121-122) ──

@pytest.mark.parametrize('value', [dict(resource='workspace', access='rw'), 'workspace'])
def test_observed_effective_grants_must_be_a_list_of_grants(value):
    with pytest.raises(resources.ResourceRecordError,
                       match='effective grants must be a list of grants'):
        build(observed=observed(effective_grants=value))


# ── round ten retained: observed backend and workload identity are text-checked (119-124) ──

@pytest.mark.parametrize('field, value, label', [
    ('backend', ' ' + BACKEND, 'observed backend'),
    ('backend', '', 'observed backend'),
    ('workload_identity', OWNER + '\x01', 'workload identity'),
    ('workload_identity', 'two words', 'workload identity'),
])
def test_observed_backend_and_workload_identity_are_text_checked(field, value, label):
    with pytest.raises(resources.ResourceRecordError, match='invalid ' + label):
        build(observed=observed(**{field: value}))
