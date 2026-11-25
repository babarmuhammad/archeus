"""fyq321 (triage r53 T-9012.6): a header the client repeats reaches the upstream whole.

The broker forwards the allowed headers; a dict comprehension kept only the last value
of a repeated name, so two `anthropic-beta` values arrived as one. The values are now
joined in the order sent, as HTTP allows for a list-valued header.
"""

from archeus.node import broker


def test_repeated_forwarded_header_keeps_every_value():
    pairs = [('anthropic-beta', 'a-1'), ('Anthropic-Beta', 'b-2'), ('x-other', 'z')]
    assert broker.forwarded_headers(pairs) == {'anthropic-beta': 'a-1, b-2'}


def test_single_forwarded_header_is_unchanged():
    pairs = [('Content-Type', 'application/json'), ('x-other', 'z')]
    assert broker.forwarded_headers(pairs) == {'content-type': 'application/json'}
