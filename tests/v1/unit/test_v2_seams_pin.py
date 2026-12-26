"""Pins the V1 seams the V2 assistant layer needs (section 13 rows marked EXISTS,
and the three restored §12b rows C6, S15 and C7/S16: those `Task` fields are
absent and §12b still says so).

Each test pins one row as the 2026-12 seam audit describes it. A V1 change that
removes a seam turns its test red; for the §12b rows, which pin UNBUILT seams, a
V1 change that lands the field turns its test red and the §12b row must be
answered in that same change. Pure unit tests: no network, no display,
no mocks of the pinned thing (stand-ins only for inputs the pinned function
reads).
"""

import ast
import dataclasses
import inspect
import textwrap
from pathlib import Path
from types import SimpleNamespace

from archeus.api import auth, routes, schemas
from archeus.core.application import attention, conversation, grammar
from archeus.core.domain import entities, shapes, states
from archeus.core.planning import validate
from archeus.infra.eventlog import outbox
from archeus.node import isolation

ROOT = Path(__file__).resolve().parents[3]
DECISIONS = ROOT / 'docs' / 'architecture' / 'decisions'


def _text(path):
    """A doc's text with line breaks folded, so a phrase wrapped over lines still matches."""
    return ' '.join(path.read_text(encoding='utf-8').split())


def test_s01_attention_item_has_ref_and_no_own_id_or_version():
    """V2-A3b: the attention item carries `ref{kind,id}` and no id or version of its own."""
    row = SimpleNamespace(entity=SimpleNamespace(id='r1'), updated_at='2026-12-03T00:00:00Z')
    item = attention._item('approval', 'approval', row, 'open', 'x')
    assert item['ref'] == {'kind': 'approval', 'id': 'r1'}
    assert 'id' not in item and 'version' not in item


def test_s02_reconnect_replay_is_events_after_cursor_and_attention_is_off_it():
    """V2-A3b, V2-A2: SSE replays from the outbox by cursor; Attention has no cursor replay (its timeline only decodes rows, attention.py:161)."""
    params = inspect.signature(outbox.events_after).parameters
    assert 'cursor' in params and 'limit' in params
    assert not hasattr(attention, 'events_after')


def test_s03_message_entity_has_the_fields_v2_extends():
    """V2-A1: Message is the turn entity, with the text, author and reply fields V2 adds modality to."""
    fields = {f.name for f in dataclasses.fields(entities.Message)}
    assert {'id', 'conversation_id', 'author', 'text', 'in_reply_to', 'cards'} <= fields


def test_s04_device_origin_is_the_registration_path_with_local_default():
    """V2-A1 (partial: the credential read's device_origin key is not pinned; it needs seeded rows)."""
    field = entities.Device.__dataclass_fields__['origin']
    assert field.default == 'local'
    assert entities.Device._CHOICES['origin'] == ('local', 'paired')


def test_s05_post_message_refuses_an_unknown_voice_block():
    """V2-A1: POST_MESSAGE is a closed schema, so a `voice` key is refused until V2 adds one."""
    assert 'voice' not in schemas.POST_MESSAGE['properties']
    assert not schemas.POST_MESSAGE.get('open')
    body = {'text': 'hi', 'idempotency_key': 'k1', 'voice': {'engine': 'x'}}
    try:
        shapes.validate(body, schemas.POST_MESSAGE)
    except shapes.Invalid:
        return
    raise AssertionError('POST_MESSAGE accepted an unknown voice key')


def test_s06_local_token_holds_every_scope():
    """V2-A1, V2-A3a: the local token (and so any process reading the file) holds all four scopes."""
    assert auth.LOCAL_SCOPES == auth.SCOPES
    assert set(auth.LOCAL_SCOPES) == {'observe', 'control', 'approve', 'admin'}


def test_s07_apply_control_acts_on_a_verb_and_message_id_with_no_modality():
    """V2-A1, V2-A2: a resolved control verb is applied from its verb and message id alone."""
    params = inspect.signature(conversation.Conversations.apply_control).parameters
    assert {'message_id', 'verb', 'target', 'arg'} <= set(params)
    assert 'modality' not in params


def test_s08_decide_and_confirm_take_the_verb_from_the_message_path():
    """V2-A1 (T1), V2-A2 (T3): decide and confirm take their verb and message id from the text path."""
    assert 'decide' in inspect.signature(conversation.decide_by_message).parameters
    assert 'message_id' in inspect.signature(
        conversation.Conversations.confirm_by_message).parameters


def test_s09_route_dispatch_picks_decision_confirm_or_plain_path():
    """V2-A1: routes.post_message dispatches a body to confirm, decide (needs approve), or a plain turn."""
    calls = []

    class Req:
        params = {'id': 'c1'}

        def __init__(self, body, scopes):
            self.body = body
            self.principal = {'scopes': scopes}
            self.api = SimpleNamespace(conversations=SimpleNamespace(
                confirm_by_message=lambda: None))

        def run(self, fn, args):
            calls.append(fn.__name__)
            return ('ran', fn.__name__)

    def confirm_by_message():
        pass

    req = Req({'text': 'stop', 'confirm': {'message_id': 'm1'}}, ('control',))
    req.api.conversations.confirm_by_message = confirm_by_message
    assert routes.post_message(req)[1] == ('ran', 'confirm_by_message')
    assert routes.post_message(Req({'text': 'hi'}, ('control',)))[1] == ('ran', 'post_message')
    try:
        routes.post_message(Req({'text': 'ok', 'decision': {'approval_id': 'a', 'action_hash': 'h'}},
                                ('control',)))
    except routes.Refused:
        pass
    else:
        raise AssertionError('a decision without the approve scope was not refused')
    assert calls == ['confirm_by_message', 'post_message']


def test_s10_bare_stop_parses_to_the_stop_verb_partial():
    """V2-A2 (partial: the stop_running-or-cancel split needs a mission row; only the parse is pinned)."""
    assert grammar.VERBS['stop'] == 'stop'
    assert grammar.parse('stop') == grammar.Parsed('stop', '')


def test_s11_adr_0050_says_a_spoken_stop_goes_through_the_grammar():
    """V2-A2: ADR-0050 section 4 is the text the V2 stop rule must amend."""
    text = _text(DECISIONS / 'ADR-0050.md')
    assert 'A spoken "stop" is a user message and goes through the grammar' in text


def test_s12_adr_0050_and_0042_say_never_accepted_by_voice_alone():
    """V2-A1: the 'by voice alone' wording in ADR-0050 section 2 and ADR-0042 section 7."""
    assert 'never accepted by voice alone' in _text(DECISIONS / 'ADR-0050.md')
    assert 'never accepted by voice alone' in _text(DECISIONS / 'ADR-0042.md')


def test_s13_csp_script_src_is_self_with_no_wasm_eval():
    """V2-A1 (option B), V2-A0c: script-src is 'self' only, so WASM compile is blocked."""
    assert "script-src 'self';" in auth.CSP
    assert 'wasm-unsafe-eval' not in auth.CSP


def test_s17_empty_touches_adds_no_edge_and_problems_does_not_read_it():
    """PV-28 (V1.x part): serialise adds no edge for empty touches, and problems raises nothing about touches."""
    tasks = [{'key': 'a', 'touches': []}, {'key': 'b', 'touches': []}]
    _, added = validate.serialise(tasks)
    assert added == []
    assert not any('touches' in p for p in validate.problems(
        [{'key': 'a', 'title': 't', 'kind': 'code', 'touches': []}]))


def test_s18_task_machine_has_paused_and_skipped_but_no_rejected():
    """PV-23, PV-28: the task states V2 maps to A2A names are PAUSED and SKIPPED; REJECTED is absent."""
    task_states = states.states('task')
    assert 'PAUSED' in task_states and 'SKIPPED' in task_states
    assert 'REJECTED' not in task_states


def test_s19_attention_kinds_are_a_fixed_tuple_that_includes_mission():
    """PV-28 (V1.x part): KINDS is a fixed tuple and reuses the 'mission' kind for card reasons."""
    assert isinstance(attention.KINDS, tuple)
    assert 'mission' in attention.KINDS


def test_s22_broad_principals_include_all_application_packages():
    """V2-A5, V2-A4: the broad-principal list the ACL checks use names ALL APPLICATION PACKAGES."""
    assert isolation.BROAD_PRINCIPALS['S-1-15-2-1'] == 'ALL APPLICATION PACKAGES'
    assert 'S-1-1-0' in isolation.BROAD_PRINCIPALS


# ── s23, s24: the two seams the audit above does not cover (T-3352) ──

def _strings(node):
    """The string literals in *node*: one `Constant`, or the members of a tuple/list/set."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        out = set()
        for element in node.elts:
            out |= _strings(element)
        return out
    return set()


def _is_verb(node):
    return isinstance(node, ast.Name) and node.id == 'verb'


def _tested(node):
    """The verbs one comparison tests: `verb == 'x'`, `'x' == verb` and `verb in ('a', 'b')`.
    Anything not compared to the `verb` name itself (a `resolution == 'answered'` test) is
    not a dispatch and is not collected."""
    if not isinstance(node, ast.Compare):
        return set()
    named = set()
    for op, comparator in zip(node.ops, node.comparators):
        if isinstance(op, (ast.Eq, ast.In)) and _is_verb(node.left):
            named |= _strings(comparator)
        if isinstance(op, ast.Eq) and _is_verb(comparator):
            named |= _strings(node.left)
    return named


def _body(source, name):
    """The ast of the function *name* whose own source is *source*."""
    for node in ast.walk(ast.parse(textwrap.dedent(source))):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError('%s is not in the source it was read from' % name)


def _dispatch(fn):
    """(the verbs an if/elif chain dispatches on, the statements of its trailing bare else),
    read as ast. An `elif` is the nested `If` in `orelse`, so only the chain's last branch,
    the one with no test, is returned as the tail."""
    handled, tail = set(), []
    for node in ast.walk(fn):
        if isinstance(node, ast.Compare):
            handled |= _tested(node)
        elif isinstance(node, ast.If) and any(_tested(n) for n in ast.walk(node.test)):
            if node.orelse and not any(isinstance(n, ast.If) for n in node.orelse):
                tail = node.orelse
    return handled, tail


def _calls(statements, name):
    """Do any of *statements* call the plain function *name*."""
    return any(isinstance(node, ast.Call) and getattr(node.func, 'id', None) == name
               for stmt in statements for node in ast.walk(stmt))


def _renames(fn):
    """(the verbs `resolve` takes a verb away from, what it hands back instead): the
    `if verb == 'stop': verb = 'stop_running' if ... else 'cancel'` rewrite read off the ast,
    so a renamed verb is excused only while the grammar itself still renames it."""
    renamed, instead = set(), set()
    for node in ast.walk(fn):
        if isinstance(node, ast.If) and _tested(node.test):
            for stmt in node.body:
                if isinstance(stmt, ast.Assign) and any(_is_verb(t) for t in stmt.targets):
                    renamed |= _tested(node.test)
                    instead |= _strings(stmt.value)
    return renamed, instead


def test_s23_every_verb_the_grammar_can_emit_is_a_verb_apply_control_can_act_on():
    """V2-A2: every verb the grammar can hand back is a verb `apply_control` obeys — ADR-0050
    §4 (S11) is the text a spoken stop amends, and V2 adds its speakable verbs to this table.

    The emitted set is read from `grammar.VERBS`/`grammar.ALL_VERBS` (never written out here),
    plus `stop_running`, which no word maps to directly: a bare `stop` on an EXECUTING mission
    is resolved to `stop_running`/`cancel` (`grammar.py:162-165`) and so is what the handler
    must name. The handled set is the string literals the `apply_control` if/elif chain
    compares `verb` to, walked as ast — not a substring of the source, which a comment would
    satisfy — and the chain's trailing else counts as the branch that swallows `remember`.
    `stop` is the one table verb the chain does not name, and it is excused only while
    `resolve` itself rewrites it (`grammar.py:162-165`, read off the ast, not a skip list):
    the words never hand the handler a bare `stop`.
    """
    emitted = set(grammar.VERBS.values()) | set(grammar.ALL_VERBS.values()) | {'stop_running'}
    handled, tail = _dispatch(_body(
        inspect.getsource(conversation.Conversations.apply_control), 'apply_control'))
    renamed, instead = _renames(_body(inspect.getsource(grammar.resolve), 'resolve'))
    assert handled and {'pause', 'estop'} <= handled      # an empty or blind walk fails loudly
    assert 'remember' not in handled                      # the else branch takes it, never a test
    assert instead <= handled                             # a rename lands on an obeyed verb
    assert tail and _calls(tail, '_remember'), \
        "apply_control's trailing else is not the branch that writes the `remember` note"
    silence = emitted - handled - renamed - {'remember'}   # the catch-all swallows `remember`
    assert silence == set(), ('verbs Core would silently ignore: %s' % sorted(silence))


# the capture / ASR / wake-word names that belong to a client and never to Core
_AUDIO_MODULES = {'wave', 'audioop', 'pyaudio', 'sounddevice', 'soundfile',
                  'speech_recognition', 'vosk', 'pvrecorder', 'sherpa_onnx'}
_AUDIO_WORDS = ('wake_word', 'wakeword', 'microphone', 'keyword_spotting')


def _identifier_words(node):
    """The plain words a node spells: a string literal, a name, an attribute, an argument,
    a `def`/`class`, or an import alias."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value.lower()}
    words = [getattr(node, key, None) for key in ('id', 'attr', 'arg', 'name')]
    return {w.lower() for w in words if isinstance(w, str)}


def test_s24_no_audio_capture_or_wake_word_lives_inside_core():
    """V2 §9 ("speech, STT, TTS, VAD, wake words … microphone capture" never enter V1) and
    ADR-0050 §10 ("Nothing speech-related runs in Core"): capture, the wake word and ASR are
    the client's, or a local device component's (ADR-0050 §1), never Core's — the backlog's
    one-line prohibition is "not allowed: audio inside Core" (`.collab/BACKLOG.md:32`; the
    seam audit above has no audio row, so this pin quotes the backlog rather than a row id).
    """
    package, seen_files = ROOT / 'archeus', 0
    for path in sorted(package.rglob('*.py')):
        if {'tests', 'tools'} & set(path.relative_to(package).parts):
            continue                                    # the research harnesses may use audio
        seen_files += 1
        tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules = {node.module}
            else:
                modules = set()
            for module in modules:
                bad = _AUDIO_MODULES & set(module.split('.'))
                assert not bad, '%s imports the audio module %s' % (path, sorted(bad))
            words = _identifier_words(node)
            hit = [w for w in _AUDIO_WORDS if any(w in text for text in words)]
            assert not hit, '%s names %s (%s)' % (path, sorted(hit), type(node).__name__)
    assert seen_files > 100, 'the scan walked %d files, not the product package' % seen_files



# --- §12b "V1 seams that gate V2 phases (three rows restored)": C6, S15, ----
# C7/S16. The rows state these Task fields are unbuilt; the pins below bind on
# field NAMES, never line numbers, and go red the day a V1 change lands one.
# That is when the §12b row must be answered - the owner decisions (Q4, Q8,
# Q5/Q6) are not answered here.


def test_c6_task_has_no_issued_base_revision_while_execution_carries_seed_revision():
    """PV-28 (V1.x part), PV-24: §12b C6 (open Q4), both halves. Task carries no base revision of either spelling; Execution already carries the seed_revision the compare must precede, guarded by the SEED_REVISION grammar the V1.x builder must reuse."""
    task_fields = {f.name for f in dataclasses.fields(entities.Task)}
    assert 'issued_base_revision' not in task_fields
    assert not [n for n in task_fields if n.startswith('issued')]
    # the row was corrected 2026-12-10 (design-v2-r64 #2): the field it names
    # today is `Task.base_revision`, added INSIDE _FROZEN with the dispatch
    # contract - so pin the absence of that spelling too, or the pin stays
    # green while the seam is actually built. Its _FROZEN membership is the
    # row's own choice and is not pinned absent.
    assert 'base_revision' not in task_fields
    assert 'issued_base_revision' not in entities.Task._FROZEN
    assert entities.Execution.__dataclass_fields__['seed_revision'].default is None
    assert entities.SEED_REVISION.fullmatch('a' * 40)


def test_s15_task_carries_no_claim_lease_or_writer_thread_field():
    """PV-24 (V2 external lane): §12b S15 (open Q8). No claimed_by, claimed_at or lease spelling on Task, so the claim-in-the-same-transaction rule the row asks for has no code side to drift from yet."""
    task_fields = {f.name for f in dataclasses.fields(entities.Task)}
    assert not [n for n in task_fields if n.startswith('claimed') or 'lease' in n]


def test_c7_s16_task_has_no_verify_command_or_review_gate():
    """PV-28 (V1.x part): §12b C7 and S16 (open Q5, Q6). Task has no verify_command and no review_gate."""
    task_fields = {f.name for f in dataclasses.fields(entities.Task)}
    assert 'verify_command' not in task_fields and 'review_gate' not in task_fields


def test_a_stored_plan_task_without_the_three_seam_fields_still_validates():
    """PV-28 (V1.x part): §12b C7/S16 (open Q5, Q6), the "old plans keep their digest" half. A plan task without any of the three seam field families is VALID today, so the fields must arrive as defaults (`None`, `none`, the row's own wording) and this test must stay green when they do."""
    problems = validate.problems([{'key': 'a', 'title': 't', 'kind': 'code_change'}])
    assert not [p for p in problems
                if any(w in p for w in ('base', 'claim', 'lease', 'verify', 'review'))]


def test_the_v2_doc_still_writes_the_three_rows_as_open_and_names_the_note():
    """PV-28 (V1.x part), PV-24: §12b C6, S15, C7/S16 (open Q4, Q8, Q5, Q6), the doc side. §12b still states the three rows as open and names the source note; a row quietly answered or deleted goes red here while the code is unchanged. Wording asserted is the CORRECTED row (2026-12-10): the C6 row now adds `Task.base_revision`, not the card-era `issued_base_revision`."""
    text = _text(ROOT / 'docs' / 'architecture' / 'ARCHEUS_V2_ASSISTANT_LAYER.md')
    assert 'None is answered here; C6, S15 and S16 stay open' in text
    assert '`Task` has no base revision' in text
    assert 'Add `Task.base_revision`' in text
    assert '`Task` has no claim and no lease' in text
    assert 'Add `claimed_by`, `claimed_at` and a lease' in text
    assert '`Task` has no `verify_command` or `review_gate`' in text
    assert 'Add the two fields with defaults (`None`, `none`)' in text
    assert (ROOT / 'docs' / 'research' / '2026-12-pv28-mission-cards-design-note.md').exists()
