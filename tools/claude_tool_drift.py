"""Compare the installed Claude Code's tools with the checked-in snapshot
(ADR-0052 §6's drift test, against the installed CLI; p20-design-gate slice F).

    py tools/claude_tool_drift.py --home <config dir> [--json]

--home is required: the start-up runs on that config dir and no account home is ever
picked for you (Q272).

Record-only and makes no model call: Claude Code is started on the account,
with every HTTPS connection refused (a proxy on a port that is bound and never
listens), and stopped as soon as it reports its `init` event. For every model
of the snapshot it starts twice: under the narrowest settings sources (the
snapshot's `tools`, less what `model_only` gives other models) and with slash
commands on (`with_slash_commands` too). Once more with `--tools` naming every
mapped name plus `Skill`, which proves the CLI keeps exactly the offered ones
and drops the rest (`mapped_not_offered`) without a word.

Exit 0: no drift. Exit 1: drift, printed. Exit 2: the CLI could not be read.
"""

import argparse
import json
import os
import queue
import re
import socket
import subprocess
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from archeus.harnesses.claude_code import tools  # noqa: E402
from claude_sessions import config, proc  # noqa: E402

NARROW = ['--setting-sources', '', '--strict-mcp-config']
#: the child gets these and nothing else: no API keys, cloud credentials or tokens.
#: The home variables are not kept: they come only from --home, in _env.
ENV_KEEP = {'PATH', 'PATHEXT', 'SYSTEMROOT', 'SYSTEMDRIVE', 'COMSPEC', 'WINDIR', 'LANG', 'LC_ALL',
            'LC_CTYPE'}
NETWORK_HINT = re.compile(r'ENOTFOUND|EAI_AGAIN|getaddrinfo|ENETUNREACH|ETIMEDOUT', re.I)


def _env(home, port):
    env = {k: v for k, v in os.environ.items() if k.upper() in ENV_KEEP}
    env.update(CLAUDE_CONFIG_DIR=home, HOME=home, USERPROFILE=home, TEMP=home, TMP=home, TMPDIR=home,
               HTTPS_PROXY='http://127.0.0.1:%d' % port,
               HTTP_PROXY='http://127.0.0.1:%d' % port, DISABLE_AUTOUPDATER='1')
    return env


def _init(exe, home, extra, port, refusals=None):
    env = _env(home, port)
    p = subprocess.Popen([exe, '-p', '--output-format', 'stream-json', '--verbose',
                          '--max-turns', '1', '--no-session-persistence'] + NARROW + extra,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, cwd=ROOT, env=env,
                         start_new_session=os.name != 'nt')
    err = []
    reader = threading.Thread(target=lambda: err.extend(p.stderr), daemon=True)
    reader.start()
    try:
        p.stdin.write(b'tool drift check')
        p.stdin.close()
    except OSError:
        proc.kill_tree(p)
        return None
    q = queue.Queue()
    threading.Thread(target=lambda: [q.put(x) for x in p.stdout] + [q.put(None)],
                     daemon=True).start()
    init = None
    try:
        while True:
            line = q.get(timeout=60)
            if line is None:
                break
            if b'"subtype":"init"' in line:
                try:
                    init = json.loads(line)
                except ValueError:
                    init = None
                break
    except queue.Empty:
        pass
    finally:
        proc.kill_tree(p)
    reader.join(5)
    if reader.is_alive():
        # the CLI exited but a descendant still holds its stderr: kill the group (POSIX only)
        proc.terminate_tree(p, p.pid)
        reader.join(2)
    if reader.is_alive():
        why = 'the CLI stderr did not close, so it cannot be checked: run refused'
    else:
        hits = [e for e in list(err) if NETWORK_HINT.search(e.decode('utf-8', 'replace'))]
        why = ('network-looking output from the CLI, run refused: %s'
               % hits[0].decode('utf-8', 'replace').strip()[:200]) if hits else None
    if why is None and not init:
        return init
    # a close on a pipe whose reader is still inside it blocks: give it a moment, then leave it
    for stream in (p.stdout, p.stderr):
        closer = threading.Thread(target=stream.close, daemon=True)
        closer.start()
        closer.join(1)
    if why is None:
        return init
    sys.stderr.write(why + '\n')
    if refusals is not None:
        refusals.append(why)
    return None


def _norm(names):
    return {tools.ALIASES.get(n, n) for n in names if not n.startswith('mcp__')}


def expected(model, *, slash=False):
    snap = tools.SNAPSHOT
    got = _norm(snap['tools']) - {t for t, ms in snap['model_only'].items() if model not in ms}
    return got | _norm(snap['with_slash_commands']) if slash else got


def check(home, exe=None):
    """{version, drift: [...], observed: {...}}; drift empty when none."""
    home = os.path.abspath(os.path.expanduser(home))
    exe = exe or config.get_claude_exe()
    if not exe:
        return {'version': '', 'error': 'no Claude Code executable found'}
    try:
        printed = subprocess.run([exe, '--version'], capture_output=True, text=True,
                                 encoding='utf-8', errors='replace', timeout=60,
                                 env=_env(home, 0)).stdout.split()
    except (OSError, UnicodeDecodeError, subprocess.TimeoutExpired) as exc:
        return {'version': '', 'error': '%s did not run: %s' % (exe, exc)}
    if not printed:
        return {'version': '', 'error': '%s printed no version' % exe}
    version = printed[0]
    mapped = [t for ts in tools.TOOLS.values() for t in ts]
    dead = socket.socket()
    try:
        dead.bind(('127.0.0.1', 0))             # bound, never listening: refused
        port = dead.getsockname()[1]
        runs, want, refusals = {}, {}, []
        for m in tools.SNAPSHOT['models']:
            runs[m] = _init(exe, home, ['--model', m, '--disable-slash-commands'], port, refusals)
            runs[m + '+slash'] = _init(exe, home, ['--model', m], port, refusals)
            want[m], want[m + '+slash'] = expected(m), expected(m, slash=True)
        runs['mapped'] = _init(exe, home, ['--tools', ','.join(mapped + [tools.SKILL])], port, refusals)
        want['mapped'] = (set(mapped) & tools.offered()) | {tools.SKILL}
    finally:
        dead.close()
    if not all(runs.values()):
        if refusals:
            return {'version': version, 'error': refusals[0]}
        return {'version': version, 'error': 'no init event from %s for %s' % (
            exe, [k for k, v in runs.items() if not v])}
    got = {k: _norm(v.get('tools') or ()) for k, v in runs.items()}
    drift = []
    if version != tools.SNAPSHOT['version']:
        drift.append('version %s, snapshot %s' % (version, tools.SNAPSHOT['version']))
    for k in runs:
        if got[k] != want[k]:
            drift.append('%s: new %s, gone %s' % (k, sorted(got[k] - want[k]),
                                                  sorted(want[k] - got[k])))
    offered = set().union(*(got[m + '+slash'] for m in tools.SNAPSHOT['models']))
    not_offered = sorted(set(mapped) - offered)
    if not_offered != sorted(tools.SNAPSHOT['mapped_not_offered']):
        drift.append('mapped but not offered: %s, snapshot %s' % (
            not_offered, sorted(tools.SNAPSHOT['mapped_not_offered'])))
    return {'version': version, 'drift': drift,
            'observed': {k: sorted(v) for k, v in got.items()}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--home', required=True, help='the Claude config dir the start-up runs on')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    out = check(a.home)
    if a.json:
        print(json.dumps(out, indent=1))
    elif out.get('error'):
        print(out['error'])
    else:
        print('Claude Code %s: %s' % (out['version'], '; '.join(out['drift']) or 'no drift'))
    return 2 if out.get('error') else 1 if out['drift'] else 0


if __name__ == '__main__':
    sys.exit(main())
