"""The user's ask for a review of a worktree's changes (fyq1795), and what is kept of it.

The request and its end are two events on the repository; what a call answered is one
content-addressed blob whose address the second event carries. Events are readable under
`observe` and the findings are not, so no payload holds a word of them. A review is kept
as long as events are (`retention.EVENT_DAYS`)."""

import json
import re

from ...infra.artifacts import store
from ...infra.eventlog import consumers
from ..domain import entities
from ..domain.events import new_event
from ..domain.values import Ref
from ..homes import scrub_shape, scrub_text
from ..redact import redact
from . import errors as A
from . import lifecycle

OF = ('working', 'staged', 'branch')
REQUESTED, ENDED = 'repository.review_requested', 'repository.review_ended'
#: review calls one project may make per UTC day (owner, Q493); one that
#: reached no model (gated, unavailable, stopped) does not count
REVIEWS_PER_DAY = 10

SAYS = {
    'pending': 'Asked. Archeus is working on it.',
    'ok': '',
    'stopped': 'The emergency stop is on, so no review was made.',
    'gated': 'No review was made: no account may be used for Archeus\u2019s own calls until '
             'you permit it under provider terms.',
    'unavailable': 'Nothing was reviewed: no account could take the call.',
    'failed': 'The review failed.',
    'invalid': 'The model\u2019s answer was not in the form asked for, twice, so none of it '
               'is shown.',
    'nothing': 'There is nothing readable to review in this comparison, so nothing was sent.',
    'unreadable': 'The changes could not be read, so nothing was sent.',
}
#: shown in place of a review made with the rules to a device that may not read them:
#: the answer can quote them
WITHHELD = ('This review was made with the project\u2019s rules; reading it needs the admin '
            'scope.')


def _capped(n):
    return ('Archeus makes %d %s a day for each project, and today\u2019s %s used. Ask again '
            'tomorrow.' % (n, 'review' if n == 1 else 'reviews', 'is' if n == 1 else 'are'))


def events(conn, repo_id):
    """(seq, at, type, payload) of the repository's review events, oldest first."""
    return [(seq, at, type_, json.loads(payload)) for seq, at, type_, payload in conn.execute(
        "SELECT seq, at, type, payload FROM events WHERE subject_kind = 'repository' AND "
        'subject_id = ? AND type IN (?, ?) ORDER BY seq', (repo_id, REQUESTED, ENDED))]


def _latest(conn, repo_id, tree, of):
    """(the newest request's (seq, at, rules) or None, how it ended or None, the newest `ok`
    end, the newest `ok` end of a request without the rules). A request the knowledge
    consumer has passed with no end written has failed."""
    asked, ends, ok, plain, ruled = None, {}, None, None, {}
    # read before the events: an end is written before the cursor passes its request
    passed = consumers.cursor(conn, 'knowledge')
    for seq, at, type_, p in events(conn, repo_id):
        if (p['tree'], p['of']) != (tree, of):
            continue
        if type_ == REQUESTED:
            ruled[seq] = p.get('rules', True)
            asked = (seq, at, ruled[seq])
        else:
            ends[p['request']] = (at, p)
            if p['state'] == 'ok':
                ok = (at, p)
                # a request no longer kept counts as one with the rules
                if not ruled.get(p['request'], True):
                    plain = ok
    ended = ends.get(asked[0]) if asked else None
    if asked and not ended and passed >= asked[0]:
        ended = (asked[1], {'state': 'failed'})
    return asked, ended, ok, plain


def request_review(tx, *, actor, repository_id, tree, of, rules):
    """One event the knowledge worker answers with one call. Asked again while the last ask
    is not answered, nothing new happens. Core reads the changes itself, then."""
    if actor.kind != 'user_device':
        raise A.NotPermitted('only the user asks for a review')
    if of not in OF:
        raise ValueError('a comparison is working, staged or branch')
    if not re.fullmatch('[0-9a-f]{24}', tree):
        raise ValueError('a worktree is named by its id')
    repo = lifecycle.load(tx, entities.Repository, repository_id).entity
    if repo.removed_at:
        raise lifecycle.NotFound(repository_id)
    asked, ended, _ok, _plain = _latest(tx.conn, repo.id, tree, of)
    if asked and not ended:
        seq = asked[0]
    else:
        seq = tx.append(new_event(REQUESTED, Ref('repository', repo.id), actor,
                                  payload={'tree': tree, 'of': of, 'rules': rules},
                                  workspace=repo.workspace_id, project=repo.project_id)).seq
    return {'repository_id': repo.id, 'tree': tree, 'of': of, 'seq': seq}


def record_end(tx, *, actor, repository_id, payload):
    repo = lifecycle.load(tx, entities.Repository, repository_id).entity
    tx.append(new_event(ENDED, Ref('repository', repo.id), actor, payload=dict(payload),
                        workspace=repo.workspace_id, project=repo.project_id))


def _blob(p):
    try:
        return json.loads(store.get(p['sha']).decode('utf-8'))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _said(r, now):
    """The kept review *r* as both screens say it, beside the comparison *now*."""
    from ..world.review import compared_hash
    listed, moved = r['findings'], None
    if now['status'] == 'ok':
        moved = r['hash'] != compared_hash(now) or r['head'] != now.get('head', '')
    n = len(listed) + r['more']
    summary = ('No problems found. That is a model\u2019s opinion, not an approval.' if not n else
               '%d %s found. A model\u2019s opinion: check each before acting on it.'
               % (n, 'problem' if n == 1 else 'problems'))
    notes = ['Made on an earlier state: the changes have moved since.' if moved else
             'Whether the changes have moved since cannot be read now.' if moved is None else '']
    notes.append('Files whose text was sent: %d%s.'
                 % (r['files'], ', at commit ' + r['head'] if r['head'] else ''))
    for count, words in (
            (r['named_only'], 'Files only named, their text not sent: %d.'),
            (r['lines_left_out'], 'Lines of the changes not sent: %d.'),
            (r['files_omitted'], 'Further files not sent: %d.'),
            (r['lines_cut'], 'Long lines cut before sending: %d.'),
            (r['below'], 'Findings below 80 confidence, not listed: %d.'),
            (r['unknown_file'], 'Findings dropped for naming a file that is not in the '
                                'comparison: %d.'),
            (r['more'], 'Further findings not listed: %d.')):
        notes.append(words % count if count else '')
    notes.append('The changes were too long to read whole, so the last files were not sent.'
                 if r['changes_cut'] else '')
    notes.append({'sent': 'The project\u2019s CLAUDE.md was sent as its rules.',
                  'cut': 'Only the start of the project\u2019s CLAUDE.md was sent.',
                  'none': 'No project rules were sent: there is no CLAUDE.md.',
                  'unreadable': 'No project rules were sent: CLAUDE.md could not be read.',
                  'not_admin': 'The project\u2019s rules were not sent: that needs the admin '
                               'scope.'}
                 [r['rules']])
    return {'findings': listed, 'moved': moved, 'head': r['head'], 'summary': summary,
            'notes': [x for x in notes if x]}


def view(conn, repo_id, tree, of, now, homes, admin):
    """What the comparison *now* (a `worktrees.diff` answer) shows beside it: how the last
    ask stands, and the last review there is; None when none was ever asked. Without
    *admin* nothing of an answer to a request that carried the rules is in it."""
    asked, ended, ok, plain = _latest(conn, repo_id, tree, of)
    if asked is None:
        return None
    shown = lambda s: scrub_shape(scrub_text(redact(s), homes))
    state = ended[1]['state'] if ended else 'pending'
    says = _capped(REVIEWS_PER_DAY) if state == 'capped' else SAYS.get(state, SAYS['failed'])
    if ended and state != 'ok' and (admin or not asked[2]):
        why = (_blob(ended[1]) or {}).get('reason')
        if why and state in ('unavailable', 'failed'):
            says = '%s %s' % (says, shown(why))
    withheld = None
    if not admin and ok != plain:
        withheld, ok = {'at': ok[0], 'says': WITHHELD}, plain
    review = _blob(ok[1]) if ok else None
    if review is not None:
        for f in review['findings']:
            for key in ('file', 'summary', 'detail'):
                f[key] = shown(f[key])
        review = dict(_said(review, now), at=ok[0])
    return {'state': state, 'says': says, 'at': ended[0] if ended else asked[1],
            'review': review, 'withheld': withheld}
