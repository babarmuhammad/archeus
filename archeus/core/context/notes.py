"""The text of a meeting's notes blob, for the context gather and the decisions pass.

A missing or corrupt blob (OSError, or ValueError from a failed hash check) is a soft gap:
the meeting still counts with its name, and the log says which blob it was (owner answer 129)."""

import logging

from ...infra.artifacts import store as artifacts

log = logging.getLogger('archeus.core')


def read_notes(artifact_id, meeting_id):
    try:
        return artifacts.get(artifact_id).decode('utf-8', 'replace')
    except (OSError, ValueError) as err:
        log.warning('meeting %s notes blob %s unreadable, name only: %s', meeting_id, artifact_id, err)
        return ''
