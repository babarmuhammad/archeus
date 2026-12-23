"""The Models part of the TUI's Resources: the same read as the web client,
in words, grouped by tool."""

from archeus.cli.tui import screens as SC
from claude_sessions import render

from .test_acceptance import _StubApp


def _text(models):
    app = _StubApp({'/v1/harnesses': {'harnesses': []}, '/v1/accounts': {'accounts': []},
                    '/v1/models': models})
    doc = SC.Doc(app, 100)
    SC.resources_section(app, doc)
    return '\n'.join(render.strip_ansi(x['text']) for x in doc.lines)


def test_each_tool_shows_its_offers_in_words_and_its_catalogue_apart():
    offer = {'harness_id': 'h', 'account_id': 'a1', 'account_label': 'Work', 'model_id': 'm-1',
             'name': 'Model One', 'context_window': None, 'state': 'AVAILABLE', 'reason': None,
             'until': None, 'served_at': None}
    text = _text({
        'tools': [{'harness_id': 'h', 'name': 'Tool H', 'installed': True,
                   'notes': ['Home: not asked.']}],
        'catalogue': [{'harness_id': 'h', 'id': 'm-2', 'name': 'Model Two', 'source': 'bundled',
                       'observed_at': None}],
        'offers': [offer, dict(offer, model_id='m-3', name='Model Three', state='DISABLED',
                               reason='You turned this account off.')]})
    for want in ('Tool H', 'Model One', 'Work', 'unproven', 'Model Three',
                 'Turned off: You turned this account off.', 'Home: not asked.',
                 '1 model in its catalogue', 'Model Two', 'built-in list'):
        assert want in text, want
    assert 'DISABLED' not in text and 'm-1' not in text


def test_a_ready_offer_that_only_small_calls_still_use_says_so():
    text = _text({'tools': [{'harness_id': 'h', 'name': 'Tool H', 'installed': True, 'notes': []}],
                  'catalogue': [],
                  'offers': [{'harness_id': 'h', 'account_id': 'a1', 'account_label': 'Work',
                              'model_id': 'm', 'name': 'M', 'context_window': None,
                              'state': 'AVAILABLE', 'reason': 'Missions wait.', 'until': None,
                              'served_at': None}]})
    assert 'Missions wait.' in text


def test_a_tool_with_no_offer_says_so():
    text = _text({'tools': [{'harness_id': 'h', 'name': 'Tool H', 'installed': False,
                             'notes': []}], 'catalogue': [], 'offers': []})
    assert 'not installed' in text
    assert 'No model of Tool H is listed' in text


def test_a_catalogue_that_cannot_be_read_does_not_take_the_accounts_with_it():
    text = _text({'tools': [{'harness_id': 'h', 'name': 'Tool H', 'installed': True, 'notes': []}],
                  'catalogue': [{'harness_id': 'h', 'id': None, 'name': None, 'source': 'bundled',
                                 'observed_at': None}], 'offers': []})
    assert 'Could not read the models' in text and 'No account registered.' in text
