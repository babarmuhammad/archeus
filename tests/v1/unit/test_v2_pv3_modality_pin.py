"""Pins the PV-3 invariant the V2 register asserts four times and nothing tests.

Four rows of `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` say, in four
voices, that the V1 domain model has no modality field at all: §4 row 12
("`Message` has no modality field"), §11 row 5 ("the code has no field (as
expected)"), §5 row PV-3 ("`Message.modality` + engine provenance") and §8
F-32 ("no modality field"). The binding rule behind them is ADR-0050 §9: a
voice message records its modality together with the engine and version that
produced its text, and the field and its provenance land together or not at
all (XR-7, answered (b), decides when). Today every one of those holds and not
one of them is written down in a test, so the first V2-A1 patch can half-land
the family - a `modality` with no `stt_model`/`stt_version` pair, or a POST
body that lets the client name its own modality while Core stamps nothing -
and the suite would not notice; the four rows would simply become false text.

This file is what makes those rows checkable. It pins the absence and the
closedness by field and key *names*, never by line numbers, and scans only
`archeus/` for the source-side claim (the ADRs, the V2 document and the PV-3
design note all contain these words and live under `docs/`).

Pure unit tests: no network, no display, no subprocess, no thread, no sleep,
no mocks of the pinned thing. The only I/O is reading repo sources and docs by
path under ROOT. Like `tests/v1/unit/test_v2_seams_pin.py` this is a seam and
consistency pin: all five tests are GREEN by construction, each goes red at the
moment the invariant it names is broken, and a seam pin has no red-first phase.
To see one fire, temporarily add `modality: str = None` to a scratch copy of
`entities.py`'s `Message` (never committed, never in the patch) and run.

`ROOT` and `_text` are copies of the two helpers in `test_v2_seams_pin.py:20-25`
and not imports of them: a test file must not rely on helpers in another test
file, and that file is another card's (PROPOSED-463-6) in this same queue.
"""

import dataclasses
import re
from pathlib import Path

import pytest

from archeus.api import schemas
from archeus.core.domain import entities, shapes

ROOT = Path(__file__).resolve().parents[3]
V2 = ROOT / 'docs' / 'architecture' / 'ARCHEUS_V2_ASSISTANT_LAYER.md'
NOTE = ROOT / 'docs' / 'research' / '2026-12-pv3-message-modality-design-note.md'

# The whole PV-3 family, in one name set: ADR-0050 §9 forbids landing part of it.
PV3_FIELDS = frozenset({'modality', 'stt_model', 'stt_version'})
# The words the PV-3 design note's :54 claim says no Core source names.
PV3_WORDS = re.compile(r'\b(?:modality|voice|stt_model|stt_version)\b', re.IGNORECASE)


def _text(path):
    """A doc's text with line breaks folded, so a phrase wrapped over lines still matches."""
    return ' '.join(path.read_text(encoding='utf-8').split())


def test_message_carries_neither_the_modality_nor_its_provenance_fields():
    """§4 row 12, §5 PV-3, F-32 · XR-7 answered (b) · PV-3 · V2-A1 · ADR-0050 §9, ADR-0042 §7.

    The family lands together or not at all (ADR-0050 §9), so its absence is
    pinned as one rule over the whole family and not field by field: no
    `modality`, no `stt_model`, no `stt_version`, and no field name containing
    modality or voice or starting with stt. `principal_id` is where server-side
    provenance already lands (`entities.py` `_REFS`) and must stay, so the
    future field has a named neighbour and a reviewer reading a red test sees
    which half moved.
    """
    fields = {f.name for f in dataclasses.fields(entities.Message)}
    assert PV3_FIELDS & fields == set()
    assert not [n for n in fields if 'modality' in n or 'voice' in n
                or n.startswith('stt')], sorted(fields)
    assert 'principal_id' in fields


def test_post_message_refuses_a_modality_key_exactly_as_it_refuses_voice():
    """§5 PV-3 (O7: body JSON, no migration), F-32 · XR-7 answered (b) · PV-3 · V2-A1 · ADR-0050 §9, ADR-0042 §7.

    The client-cannot-declare half, mirroring `test_s05` for the PV-3 keys. The
    schema is closed, so a body carrying `modality`, or the provenance pair, is
    refused today; if someone opens it, this is the test that says who may
    declare a modality. A closed schema is what makes PV-3's "body JSON, no
    migration" safe, and it is what keeps a voice message's provenance from
    becoming a client claim (ADR-0042 §7, "never accepted by voice alone").
    """
    assert not (PV3_FIELDS | {'voice'}) & set(schemas.POST_MESSAGE['properties'])
    assert not schemas.POST_MESSAGE.get('open')
    with pytest.raises(shapes.Invalid):
        shapes.validate({'text': 'hi', 'idempotency_key': 'k1', 'modality': 'voice'},
                        schemas.POST_MESSAGE)
    with pytest.raises(shapes.Invalid):
        shapes.validate({'text': 'hi', 'idempotency_key': 'k1',
                         'stt_model': 'x', 'stt_version': 'y'},
                        schemas.POST_MESSAGE)


def test_no_core_source_names_the_pv3_fields_at_all():
    """§11 row 5, §5 PV-3 · XR-7 answered (b) · PV-3 · V2-A1 · ADR-0050 §9, ADR-0050 §10 (ADR-0003).

    The PV-3 design note's ":54" claim made executable, and the consistency
    audit proper: nothing in `archeus/` reads a modality, voice or stt name
    today. All reads, no import, no exec, and rooted at `archeus/` alone - the
    ADRs, the V2 document and the design note contain these words and live
    under `docs/`, so a scan of the repo root would be red for the wrong
    reason. This is also the pin that catches the other direction, a Core-side
    branch on a modality name, which "nothing speech-related runs in Core"
    (ADR-0050 §10, ADR-0003) forbids outright.
    """
    offenders = [str(p.relative_to(ROOT)) for p in (ROOT / 'archeus').rglob('*.py')
                 if PV3_WORDS.search(p.read_text(encoding='utf-8'))]
    assert offenders == [], offenders


def test_the_register_still_writes_pv3_as_the_absence_the_code_keeps():
    """§4 row 12, §5 PV-3, §8 F-32, §11 row 5 · XR-7 answered (b) · PV-3 · V2-A1 · ADR-0050 §9, ADR-0042 §7.

    The doc side of the same fact, so code and doc can only drift together or
    be caught apart. The four substrings are the wording the file actually
    holds at :77, :664, :486 and :557, asserted unparaphrased. The fifth is the
    rule `test_s12` already pins in the two ADRs, re-asserted here for the V2
    document, which is the file this card audits: §5's PV-3 row quotes the
    owner's amended wording, "never by voice alone" (r59:45 item 2 amended
    ADR §1.6 Q1 to it), so that is the phrase pinned against this document.
    """
    text = _text(V2)
    assert '`Message` has no modality field' in text          # §4 row 12
    assert 'and the code has no field (as expected)' in text  # §11 row 5
    assert '`Message.modality` + engine provenance' in text   # §5 row PV-3
    assert '| F-32 | no modality field |' in text              # §8 F-32
    assert 'never by voice alone' in text                      # §5 PV-3, ADR §1.6 Q1


def test_the_pv3_design_note_is_still_the_draft_the_register_says_it_is():
    """§5 PV-3 row (line 486), A9 (line 691) · XR-7 answered (b) · PV-3 · V2-A1 · ADR-0050 §9, ADR-0050 §2.

    The research-phase artifact pin. §5 claims "the note is still DRAFT, not
    accepted" and A9 claims the pair question (`stt_model` with `stt_version`)
    is still OPEN; both are asserted here only because the note's own words
    carry them - its status line reads "Status: **DRAFT, not accepted.**" and
    its open-items section reads "The pair question stays open." - and the
    wording is quoted from the note, not guessed from the register. `stt_version`
    is not pinned against the note: the note's field table proposes `modality`
    and `stt_model` and per A9 the pair is an open question, so the code-side
    absence (probe 1) is the only place all three names belong.
    """
    assert NOTE.exists()
    assert NOTE.read_text(encoding='utf-8').splitlines()[0] == \
        '# PV-3 design note: Message.modality and engine provenance'
    text = _text(NOTE)
    assert 'The modality field and its provenance land together or not at all' in text
    assert 'never accepted by voice alone' in text
    assert 'DRAFT, not accepted' in text
    assert 'pair question stays open' in text
