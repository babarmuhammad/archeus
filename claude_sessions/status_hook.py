"""Claude Code UserPromptSubmit / Notification / Stop / SessionEnd hook: what is this session doing.

Writes `<config dir>/archeus-status/<session id>.json` ({state, ts}) so the
session list can mark a session working, waiting for you, or idle. Stdlib only,
plus hookrules' stdin reader: it runs on every turn. Never blocks: exit 0 always.
SessionEnd deletes the session's file.

Installed by archeus (hooks.install_status_hook), opt-in from the hooks menu.
"""

import contextlib
import glob
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.infra.paths import is_absolute, refused_component
from claude_sessions.hookrules import read_stdin_json

DIRNAME = 'archeus-status'
WORKING, NEEDS_INPUT, IDLE = 'working', 'needs_input', 'idle'

#: a session killed mid-turn never writes its Stop, so a state this old is a ghost
TTL = 6 * 3600
#: a staged `.tmp` lives for one write; anything older is a killed hook's debris
TMP_TTL = 3600

_STATE_OF = {'UserPromptSubmit': WORKING, 'Stop': IDLE}
_SID = re.compile(r'[\w-]+')


def _cfgdir(data):
    tp = data.get('transcript_path')
    if isinstance(tp, str) and is_absolute(tp) and os.path.basename(os.path.dirname(os.path.dirname(tp))).lower() == 'projects':
        return os.path.dirname(os.path.dirname(os.path.dirname(tp)))
    return os.environ.get('CLAUDE_CONFIG_DIR') or os.path.join(os.path.expanduser('~'), '.claude')


def _state(data):
    event = data.get('hook_event_name')
    if event != 'Notification':
        return _STATE_OF.get(event)
    kind = data.get('notification_type')
    if kind == 'auth_success':
        return None
    return IDLE if kind == 'idle_prompt' else NEEDS_INPUT


def handle(data):
    sid = str(data.get('session_id') or '')
    ended = data.get('hook_event_name') == 'SessionEnd'
    state = _state(data)
    if not (state or ended) or not _SID.fullmatch(sid) or refused_component(sid):
        return
    d = os.path.join(_cfgdir(data), DIRNAME)
    path = os.path.join(d, f'{sid}.json')
    if ended:
        # a killed hook leaves its `<sid>.<pid>.tmp` behind, so the end sweeps those too
        for stale in [path, *glob.glob(os.path.join(glob.escape(d), sid + '.*.tmp'))]:
            with contextlib.suppress(OSError):
                os.remove(stale)
        return
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, f'{sid}.{os.getpid()}.tmp')
    body = json.dumps({'state': state, 'ts': time.time()})
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())    # the rename must not name bytes that are not on the disk
        try:
            os.replace(tmp, path)
        except PermissionError:     # Windows: a reader holds the state file open; write it in place
            previous = None
            existed = os.path.exists(path)
            if existed:
                with contextlib.suppress(OSError):
                    with open(path, 'rb') as old:
                        previous = old.read()
            try:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(body)
                    f.flush()
                    os.fsync(f.fileno())
            except OSError:
                _restore(path, previous, existed)   # the truncation above must not leave the session empty
                raise
    finally:
        with contextlib.suppress(OSError):      # gone after a good replace; a failed write leaves it
            os.remove(tmp)


def _restore(path, previous, existed):
    if previous is None:
        if existed:
            _warn('state file was unreadable before the failed write and cannot be restored')
        return
    try:
        with open(path, 'wb') as f:
            f.write(previous)
            f.flush()
            os.fsync(f.fileno())
    except OSError as restore_err:              # name the error class only: the bytes are session state
        _warn('state file restore failed: %s' % type(restore_err).__name__)


def _warn(text):
    with contextlib.suppress(Exception):        # runs inside an error path: the report must never raise
        if sys.stderr is not None:              # pythonw has no stderr
            sys.stderr.write('status_hook: %s\n' % text)


def read_all(cfgdir):
    """{session id: state} for every fresh state file under one config dir."""
    d = os.path.join(cfgdir, DIRNAME)
    out = {}
    try:
        names = os.listdir(d)
    except OSError:
        return out
    now = time.time()
    for n in names:
        if n.endswith('.tmp'):
            with contextlib.suppress(OSError):
                age = now - os.path.getmtime(os.path.join(d, n))
                if age > TMP_TTL or age < -60:     # a future stamp is debris too
                    os.remove(os.path.join(d, n))
            continue
        if not n.endswith('.json'):
            continue
        try:
            with open(os.path.join(d, n), encoding='utf-8') as f:
                v = json.load(f)
            if not -60 < now - float(v['ts']) < TTL:     # NaN, inf and a stepped-back clock reap too
                os.remove(os.path.join(d, n))
            elif v['state'] in (WORKING, NEEDS_INPUT, IDLE):
                out[n[:-5]] = v['state']
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            continue
    return out


def main():
    try:
        data = read_stdin_json(sys.stdin)
        if isinstance(data, dict):
            handle(data)
    except Exception:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
