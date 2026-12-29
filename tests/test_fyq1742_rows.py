import pytest

from claude_sessions import flowgraph, transcript


def _user(text):
    return {'type': 'user', 'message': {'role': 'user', 'content': text}}


@pytest.mark.parametrize('text', [
    '<b>bold</b> is the snippet', '<?xml version="1.0"?><a/>', '<command>ls</command>',
    '<pasted_content id="1">what was pasted</pasted_content>'])
def test_a_message_that_starts_with_a_tag_of_the_person_is_kept(text):
    assert transcript._message(_user(text))['text'] == text
    assert flowgraph._said(text) == text + ' '


@pytest.mark.parametrize('text', [
    '<system-reminder>x</system-reminder>', '<command-name>/clear</command-name>',
    '<local-command-stdout></local-command-stdout>', '<task-notification>\n<task-id>1',
    '<permissions instructions>', '<artifact-content-authored-by-others/>', 'Caveat: the messages'])
def test_what_the_cli_puts_into_a_turn_stays_hidden(text):
    assert transcript._message(_user(text)) is None
    assert flowgraph._said(text) == ''


def test_a_missing_transcript_is_not_exported(tmp_path):
    ok, said = transcript.export_transcript(str(tmp_path / 'pf'), 'no-such-sid', str(tmp_path))
    assert ok is False and 'no longer exists' in said
    assert list(tmp_path.iterdir()) == []


def test_a_stored_row_that_cannot_be_read_is_named_in_the_error():
    from archeus.core.domain import entities, ids
    from archeus.infra.db import rows
    xid, at = ids.new_id('execution'), '2026-12-23T10:00:00Z'
    x = entities.Execution(id=xid, mission_id=ids.new_id('mission'), task_id=ids.new_id('task'),
                           state='ENDED_OK', started_at=at, ended_at=at)
    _cols, body = rows.encode(x, ())
    record = {'id': xid, 'version': 1, 'created_at': at, 'updated_at': at, 'created_by': 'p',
              'updated_by': 'p', 'body': body.replace('"ended_at": "%s"' % at, '"ended_at": "soon"')}
    with pytest.raises(ValueError, match="executions row %s: not a time: 'soon'" % xid):
        rows.decode(entities.Execution, record)
