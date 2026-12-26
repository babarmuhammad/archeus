"""T-3321: pin the turn seam a voice client authors through (V2-A1).

The card is the BACKLOG's own worked example — "tests that pin the V1 seams a
V2 phase needs (for example a Message modality field…)" — and the source of
truth it cites, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`, is not in
this snapshot, so every assertion below is read off the code instead: the nine
entity fields off `entities.Message` (`archeus/core/domain/entities.py:745-764`,
its `_MAX_LEN` and `_CHOICES` at `:750-751`), the eight published ones off
`schemas.TYPES['Message']` (`archeus/api/schemas.py:836-844`), and the card
shape off `TYPES['Card']` (`archeus/api/schemas.py:833-835`) plus
`entities.check_ref` (`entities.py:737-742`). No XR/PV id is quoted here for
that reason. (The line numbers the card cites for these — `schemas.py:806-814`,
`entities.py:698-710` — are stale; at the lines above the two files agree with
every list the card quotes, which is the only disagreement this card exists to
catch.)

A spoken turn becomes the same `entities.Message` a typed turn does, so what a
V2-A1 client needs is not a modality but three facts nobody pinned: that the
writer's `principal_id` is entity-only, that the author vocabulary on the wire
is a hard-coded copy of the domain's, and that `text` has exactly one ceiling,
held by the domain. A spoken card, likewise, must be an existing card type with
a ref the client can re-query.

Complement, do not copy: `test_v2_seams_pin.py:45-48` (S03) pins four field
*names* as a subset, `:58-67` (S05) pins `POST_MESSAGE` closed to a `voice`
key, and `test_gaps22_sse_a.py` pins the SSE *frame*; probe 2 below stays about
the published *schema*, so `principal_id` is asserted as a schema-visibility
fact and never as a frame payload.

Pure unit tests, the way `test_gaps_core_world_digest.py:115-121` builds
messages: no `Database.open()`, no `migrate`, no `tx.insert`, no fixture, no
thread, no sleep, no filesystem, no network.
"""

import dataclasses

import pytest

from archeus.api import schemas
from archeus.core.domain import entities, ids, shapes

#: the nine fields the turn entity holds, in declaration order (entities.py:756-764)
ENTITY_FIELDS = ['id', 'conversation_id', 'author', 'text', 'in_reply_to',
                 'cards', 'links', 'intent_id', 'principal_id']
#: what a modality field could be called; none of these may be a Message field
MODALITY_NAMES = {'modality', 'voice', 'audio', 'transcript', 'tts', 'engine', 'asr',
                  'device_id'}


def _entity_fields():
    return [f.name for f in dataclasses.fields(entities.Message)]


def _wire_props():
    return list(schemas.TYPES['Message']['properties'])


def _message(**kw):
    """A turn built the DB-free way the suite already builds one."""
    kw.setdefault('id', ids.new_id('message'))
    kw.setdefault('conversation_id', ids.new_id('conversation'))
    kw.setdefault('author', 'user')
    kw.setdefault('text', 'hi')
    return entities.Message(**kw)


# ── probe 1: the entity has nine fields and no modality ─────────────────────

def test_the_turn_entity_is_nine_fields_and_holds_no_modality():
    """V2-A1: a spoken turn is a turn; giving it a modality is a domain change, not a client one."""
    assert _entity_fields() == ENTITY_FIELDS
    assert not (set(_entity_fields()) & MODALITY_NAMES)


# ── probe 2: the wire publishes eight; the principal is the one it withholds ─

def test_the_wire_publishes_eight_and_withholds_the_principal():
    """V2-A1: which principal dictated a turn never reaches a client (schema, not frame)."""
    entity, wire = set(_entity_fields()), set(_wire_props())
    assert wire - entity == set()                       # nothing published that is not a field
    assert entity - wire == {'principal_id'}            # entity-only: the writer's principal
    required = schemas.TYPES['Message']['required']
    assert set(required) <= set(schemas.TYPES['Message']['properties'])
    assert required == ['id', 'conversation_id', 'author', 'text', 'in_reply_to',
                        'cards', 'links']               # intent_id published, optional


# ── probe 3: the author vocabulary is a copy, so pin it against its source ──

def test_the_author_vocabulary_matches_its_domain_source_exactly():
    """V2-A1: schemas.py:838 hard-codes what entities.py:751 `_CHOICES` is the source of."""
    assert (schemas.TYPES['Message']['properties']['author']['enum']
            == list(entities.Message._CHOICES['author'])
            == ['user', 'archeus', 'system'])
    # and the domain refuses both a new author and a near-miss of one
    with pytest.raises(ValueError):
        _message(author='voice')
    with pytest.raises(ValueError):
        _message(author='user ')


# ── probe 4: one ceiling on a turn's text, and it is the domain's ───────────

def test_the_text_ceiling_sits_in_the_domain_and_nowhere_else():
    """V2-A1: dictation is the only author that makes long text, and the domain is where it dies."""
    assert entities.Message._MAX_LEN == {'text': 10_000}
    assert entities.Message._WRITE_CAP == ()            # so the STORED escape cannot apply
    _message(text='a' * 10_000)                         # the ceiling itself still constructs
    with pytest.raises(ValueError):
        _message(text='a' * 10_001)
    assert 'maxLength' not in schemas.TYPES['Message']['properties']['text']


# ── probe 5: a card is a type plus one ref, and the ref must be re-queryable ─

def _card(card_type, kind='mission'):
    return {'type': card_type, 'ref': {'kind': kind, 'id': ids.new_id(kind)}}


def test_a_card_is_one_existing_type_plus_one_re_queryable_ref():
    """V2-A1: a spoken card is an existing card type, read back by the client through its ref."""
    card = schemas.TYPES['Card']
    assert set(card['properties']) == {'type', 'ref'}
    assert card['open'] is True
    assert card['required'] == ['type', 'ref']
    assert card['properties']['ref'] == {'ref': 'Subject'}
    # generated from the domain, so it cannot drift (the control for probe 3's literal)
    assert card['properties']['type']['enum'] == list(entities.CARD_TYPES)
    # a card of a real type validates; a made-up "voice" type does not
    schemas.validate(_card('estop'), schemas.TYPES['Card'])
    with pytest.raises(shapes.Invalid):
        schemas.validate(_card('voice_transcript'), schemas.TYPES['Card'])
    # the domain half: the ref is a {kind, id} the client can re-query, nothing more
    entities.check_ref({'kind': 'mission', 'id': ids.new_id('mission')}, 'a card ref')
    with pytest.raises(ValueError):
        entities.check_ref({'kind': 'mission', 'id': ids.new_id('mission'),
                            'payload': {}}, 'a card ref')
    with pytest.raises(ValueError):
        entities.check_ref({'kind': 'mission', 'id': ids.new_id('task')}, 'a card ref')
    with pytest.raises(ValueError):
        entities.check_ref('mission', 'a card ref')
