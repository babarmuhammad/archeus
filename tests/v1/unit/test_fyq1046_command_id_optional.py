"""T-2561 #5 (card fyq1046): POST_MESSAGE's `command.command_id` is read by
nothing, so it must not be required. A client that sends it keeps validating,
and one that omits it is not refused.
"""

from archeus.api import schemas


def test_a_command_without_command_id_is_accepted():
    body = {'text': '/plan', 'idempotency_key': 'k', 'command': {'name': 'plan'}}
    schemas.validate(body, schemas.POST_MESSAGE)


def test_a_command_with_command_id_is_still_accepted():
    body = {'text': '/plan', 'idempotency_key': 'k',
            'command': {'name': 'plan', 'command_id': 'c1'}}
    schemas.validate(body, schemas.POST_MESSAGE)
