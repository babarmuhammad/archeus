"""Round 52 probes (fyq222): three more token shapes in `archeus/core/redact.py`, length
caps on Message, Review, Execution, Plan and Device, a stored row over a cap, and a Glob
match that leaves the workspace through a link. Strict xfail: each probe fails under
`--runxfail` for the reason in its marker. Secret-shaped values are built at runtime from
fragments, so no literal secret sits in this file.
"""

import json
import os
import subprocess

import pytest

from archeus.core import redact
from archeus.core.domain import entities, ids
from archeus.core.execution import canonical
from archeus.infra.db import rows

B = 'Qx9Lm2Pz' + '7Rt4Vb8Nw3Kd'


@pytest.mark.xfail(strict=True, reason='redact.py has no ya29. (Google OAuth access token) rule')
def test_a_google_oauth_token_is_redacted():
    assert redact.redact('ya29.' + B * 2) == '[redacted]'


@pytest.mark.xfail(strict=True, reason='redact.py has no SG. (SendGrid key) rule')
def test_a_sendgrid_key_is_redacted():
    assert redact.redact('SG.' + B + 'Yq3e' + '.' + B * 2 + 'Yq3eAB') == '[redacted]'


@pytest.mark.xfail(strict=True, reason='redact.py has no Telegram bot token rule')
def test_a_telegram_bot_token_is_redacted():
    assert redact.redact('123456789:' + B * 2) == '[redacted]'


def test_short_text_with_these_prefixes_is_kept():
    for text in ('ya29.' + B, 'SG.' + B + '.' + B * 2, 'SG.hello.world', 'ya29.short',
                 '12:30 meeting', '123456789:short'):
        assert redact.redact(text) == text, text


def _message(text):
    return entities.Message(id=ids.new_id('message'), conversation_id=ids.new_id('conversation'),
                            author='user', text=text)


def _review(text):
    return entities.Review(id=ids.new_id('review'), mission_id=ids.new_id('mission'),
                           reviewer='r', summary=text)


def _execution(text):
    return entities.Execution(id=ids.new_id('execution'), task_id=ids.new_id('task'),
                              mission_id=ids.new_id('mission'), summary=text)


def _plan(text):
    return entities.Plan(id=ids.new_id('plan'), mission_id=ids.new_id('mission'), summary=text)


def _device(text):
    return entities.Device(id=ids.new_id('device'), principal_id=ids.new_id('principal'),
                           name=text, platform='tui')


@pytest.mark.xfail(strict=True, reason='Message.text, Review/Execution/Plan summary and '
                   'Device.name have no length cap (10,000 and 200 characters asked)')
def test_a_too_long_text_field_is_refused():
    for build, most in ((_message, 10_000), (_review, 10_000), (_execution, 10_000),
                        (_plan, 10_000), (_device, 200)):
        with pytest.raises(ValueError, match='longer than %d' % most):
            build('a' * (most + 1))


def test_a_text_at_the_cap_is_accepted():
    assert len(_message('a' * 10_000).text) == 10_000
    assert len(_device('a' * 200).name) == 200


@pytest.mark.xfail(strict=True, reason='rows.decode loads a stored Message text of 10,001 '
                   'characters as it is: no truncation to the cap on read')
def test_a_stored_text_over_the_cap_loads_truncated():
    body = {'id': ids.new_id('message'), 'conversation_id': ids.new_id('conversation'),
            'author': 'user', 'text': 'a' * 10_001}
    record = {'body': json.dumps(body), 'version': 1, 'created_at': '', 'updated_at': '',
              'created_by': '', 'updated_by': ''}
    assert len(rows.decode(entities.Message, record).entity.text) == 10_000


@pytest.mark.xfail(strict=True, reason='canonical.py classifies a Glob by its base only: a '
                   'match that resolves through a link out of the workspace stays unseen')
def test_a_glob_match_through_a_link_out_of_the_workspace_is_seen(tmp_path):
    ws, outside = tmp_path / 'ws', tmp_path / 'outside'
    ws.mkdir()
    outside.mkdir()
    (outside / 'secret.txt').write_text('x', encoding='utf-8')
    link = ws / 'link'
    try:
        os.symlink(outside, link, target_is_directory=True)
    except OSError:
        done = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(outside)],
                              capture_output=True)
        if done.returncode:
            pytest.skip('neither a symlink nor a junction can be made here')
    actions, unclassified = canonical.canonicalise('Glob', {'pattern': 'link/*.txt'},
                                                   {'workdir': str(ws)})
    assert unclassified or any(os.path.isabs(p) for a in actions for p in a.paths), actions
