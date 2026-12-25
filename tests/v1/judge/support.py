"""Helpers the judge scenarios share. Contract-level only: they use a
`CoreClient` and the rig, never Core internals."""

import json
import os
import shutil
import subprocess
import tempfile
import time

import pytest

from archeus.infra import paths

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        'fixtures', 'repos')
#: A fixture commit is the same bytes on every machine: no user config, no
#: signing, a fixed identity.
GIT_ENV = {'GIT_AUTHOR_NAME': 'judge', 'GIT_AUTHOR_EMAIL': 'judge@example.invalid',
           'GIT_COMMITTER_NAME': 'judge', 'GIT_COMMITTER_EMAIL': 'judge@example.invalid',
           'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull}


class FixtureRepo:
    """A real git repository a scenario commits to."""

    def __init__(self, path):
        self.path = path
        self.project_id = self.repository_id = None

    @classmethod
    def create(cls, name, parent):
        """A new repository in *parent* holding fixtures/repos/<name> (all
        of it but `constraints.json`), committed once."""
        dest = tempfile.mkdtemp(prefix=name + '-', dir=parent)
        shutil.copytree(os.path.join(FIXTURES, name), dest, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('constraints.json'))
        repo = cls(dest)
        repo.git('-c', 'init.defaultBranch=main', 'init', '-q')
        repo.commit('fixture %s' % name, {})
        return repo

    @staticmethod
    def constraints(name):
        """The fixture's declared constraints (CoreClient kwargs), if any."""
        spec = os.path.join(FIXTURES, name, 'constraints.json')
        if not os.path.isfile(spec):
            return []
        with open(spec, encoding='utf-8') as f:
            return json.load(f)

    def git(self, *args):
        return subprocess.run(['git', '-c', 'commit.gpgsign=false', *args], cwd=self.path,
                              check=True, capture_output=True, text=True,
                              env=dict(os.environ, **GIT_ENV)).stdout

    def head(self):
        return self.git('rev-parse', 'HEAD').strip()

    def commit(self, message, files):
        """Write *files* ({relative path: text, or None to delete}) and commit
        everything; returns the new HEAD."""
        for rel, text in files.items():
            p = os.path.join(self.path, *rel.split('/'))
            if text is None:
                os.remove(p)
                continue
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w', encoding='utf-8', newline='\n') as f:
                f.write(text)
        self.git('add', '-A')
        self.git('commit', '-q', '--allow-empty', '-m', message)
        return self.head()

#: Set by the judge's `client` fixture to the binding's `_idle()`: True when
#: nothing in the Core under test can change state on its own, so waiting for a
#: change can only time out. Until an engine runs (P3.5) that is always the
#: case, and a wait fails at once as "not built yet" instead of after 30 s.
idle = None


def wait_for(fn, timeout=30.0, interval=0.05):
    """Poll *fn* until it returns something truthy; fail the test on timeout."""
    start = time.monotonic()
    deadline = start + timeout
    what = getattr(fn, '__name__', fn)
    while True:
        got = fn()
        if got:
            return got
        if idle is not None and idle():
            got = fn()      # read before idle(): what finished in between shows only now
            if got:
                return got
            raise NotImplementedError('waiting for %s, but nothing in this Core advances '
                                      'state on its own yet (Core idle after %.1fs; last read %r)'
                                      % (what, time.monotonic() - start, got))
        if time.monotonic() > deadline:
            raise AssertionError('timed out after %.0fs waiting for %s (wait_for deadline, '
                                 '%.1fs elapsed; last read %r)'
                                 % (timeout, what, time.monotonic() - start, got))
        time.sleep(interval)


def approve_kind(client, mission_id, kind):
    """A mission made from a chat message asks to start (T-150 a), then to approve its plan, under standard: the user answers each."""
    def asked():
        return next((e for e in events_of(client, 'approval.requested')
                     if e['payload']['mission_id'] == mission_id and e['payload']['kind'] == kind), None)
    client.decide_approval(wait_for(asked)['subject']['id'], 'approve', idempotency_key=kind + '-' + mission_id)


def wait_state(client, mission_id, state, timeout=30.0):
    def reached():
        m = client.get_mission(mission_id)
        return m if m['state'] == state else None
    reached.__name__ = 'mission %s -> %s' % (mission_id, state)
    try:
        return wait_for(reached, timeout)
    except (AssertionError, NotImplementedError) as err:
        # say where everything stopped: a CI failure is otherwise read blind
        raise type(err)('%s; last states: %s%s' % (err, _last_states(client),
                                                    _core_threads(client))) from None


def _core_threads(client):
    """For a Core running in this process (the http binding): its health and
    where each of its threads is, so a Core that went quiet says why."""
    if getattr(client, 'core', None) is None:
        return ''
    import sys
    import threading
    import traceback
    names = {t.ident: t.name for t in threading.enumerate()}
    stacks = ['%s:\n%s' % (names.get(ident), ''.join(traceback.format_stack(frame)[-6:]))
              for ident, frame in sys._current_frames().items()
              if str(names.get(ident, '')).startswith('archeus')]
    try:
        health = client._call('GET', '/v1/health')
    except Exception as e:
        health = repr(e)
    return '; health: %s\n%s' % (health, '\n'.join(stacks))


def _last_states(client):
    """{kind id: last `to`} from every *.state_changed event."""
    last = {}
    for e in client.events(0):
        if e['type'].endswith('.state_changed'):
            last['%s %s' % (e['subject']['kind'], e['subject']['id'])] = e['payload'].get('to')
    return last


def events_of(client, type_, after=0):
    return [e for e in client.events(after) if e['type'] == type_]


def mission_states(client, mission_id):
    """The `to` of every mission.state_changed for one mission, in order."""
    return [e['payload']['to'] for e in events_of(client, 'mission.state_changed')
            if e['subject']['id'] == mission_id]


def knowledge_pass(client, project_id):
    """The project's initial knowledge pass once it has ended (P6, K1-K3)."""
    def ended():
        (p,) = [x for x in client.status(project_id=project_id)['projects']
                if x['id'] == project_id]
        kp = p['knowledge_pass']
        return kp if kp and kp['state'] not in ('queued', 'running') else None
    ended.__name__ = 'the knowledge pass of %s to end' % project_id
    return wait_for(ended)


#: The two session harnesses every judge Core offers (P12): two fake ids with
#: their own vocabularies, which is how H1 and R1 run "over two harnesses"
#: with no domain change (testing-strategy §6).
SESSION_HARNESSES = (('fake_a', ('fake-model', 'fake-large'), ('low', 'high')),
                     ('fake_b', ('b-small', 'b-large'), ('min', 'max')))


def session_adapters():
    from archeus.harnesses.sessions import FakeSessions
    return [FakeSessions(h, models=m, efforts=e) for h, m, e in SESSION_HARNESSES]


class SpaDriver:
    """What the SPA shows (G3): each read opens the app on a launch code, the
    way a user does, and reads the row the page rendered — never Core's API."""

    def __init__(self, tc):
        from archeus.api import server
        self.tc = tc
        if not os.path.isfile(os.path.join(server.STATIC_DIR, 'index.html')):
            self._need('the SPA is not built: npm ci && npm run build in clients/app')
        try:
            import playwright.sync_api  # noqa: F401
        except ImportError:
            self._need('playwright is not installed')

    @staticmethod
    def _need(why):
        if os.environ.get('ARCHEUS_E2E') == '1':
            pytest.fail(why)
        pytest.skip(why)

    def mission_card(self, mission_id):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            try:
                page = b.new_page()
                page.goto(self.tc.core.launch_url())
                page.evaluate("() => location.hash = '#/work'")
                row = page.locator('li[data-mission="%s"]' % mission_id)
                row.wait_for(timeout=20000)
                badge = row.locator('.state')
                return {'state': row.get_attribute('data-state'),
                        'badge_state': badge.get_attribute('data-state'),
                        'label': badge.inner_text()}
            finally:
                b.close()


class TuiDriver:
    """What the TUI shows (G3): each read opens `archeus tui` on this Core with
    the local token, presses the Work key, and reads the mission's row from the
    frame a user would see — never Core's API. The visible label is mapped back
    to a state through the one presentation table, which is only sound while
    every mission state has its own label (asserted)."""

    def __init__(self, tc):
        self.tc = tc

    def mission_row(self, mission_id):
        from archeus.cli.tui import app as A, client as C
        from archeus.cli.tui._tables import DESTINATIONS, LABELS
        from archeus.cli.tui.view import Style
        from claude_sessions import render
        labels = LABELS['mission']
        by_label = {v: k for k, v in labels.items()}
        assert len(by_label) == len(labels), 'two mission states share a label'
        app = A.App(C.Core(self.tc.port, self.tc.token), Style(), stream=False,
                    size=lambda: (160, 200))
        app.signal('stream_open')
        work = next(d['tui'] for d in DESTINATIONS if d['id'] == 'work')
        app.frame()
        app.handle(('char', work))
        app.frame()
        (line,) = [x for x in app._doc.lines
                   if x['target'] == ('open', 'mission', mission_id, None)]
        # a changed row carries the thread's rule first (P19 B2): a mark, not the label
        text = render.strip_ansi(line['text']).lstrip('│').strip()
        label = text.split(' ', 1)[1].split('  ', 1)[0]     # after the glyph, before the title
        return {'state': by_label.get(label), 'label': label, 'text': text}


class JudgeTerminal:
    """Where a judge Core "opens" a user's terminal: one JSON line per launch
    in `<ARCHEUS_HOME>/judge-terminal.jsonl` (argv, cwd, the env's keys only),
    and nothing is ever opened."""

    def __init__(self, home):
        self.path = os.path.join(str(home), 'judge-terminal.jsonl')

    def open_terminal(self, argv, *, cwd, env, title='', keep_open=False):
        with open(self.path, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'argv': list(argv), 'cwd': cwd, 'env_keys': sorted(env)})
                    + '\n')
        return object(), None

    def launches(self):
        try:
            with open(self.path, encoding='utf-8') as f:
                return [json.loads(line) for line in f if line.strip()]
        except FileNotFoundError:
            return []


class Rig:
    """What a scenario controls besides Core: the fake harness's scripts, fake
    usage and fake time, and Core's own process (testing-strategy §1.1 fixtures).

    P1 declares it; `TempCore` (P3.5) and the phases that need each lever give
    it bodies. Until then every lever fails loudly, like `InProcessClient`.
    """

    def __init__(self, client=None):
        self.client = client

    def _pending(self, what, phase):
        raise NotImplementedError('judge rig: %s arrives with %s' % (what, phase))

    def script_harness(self, task_key, steps):
        """Make the fake harness run *steps* (fake_agent.py format) for the task
        keyed *task_key* (`t1`, `t2`, … — Core keys a plan's tasks, P8). Given a
        body in P8, the first phase whose scenario (S6) needs it."""
        if not hasattr(self.client, '_script'):
            self._pending('scripting the fake harness for this binding', 'P8')
        self.client._script(task_key, list(steps))

    def usage(self, account_id, window, utilisation_pct):
        """Report provider usage for an account (FakeUsageFeed, P10): what the
        scripted feed the Core under test reads says from now on."""
        if not hasattr(self.client, '_report_usage'):
            self._pending('the fake usage feed for this binding', 'P10')
        self.client._report_usage(account_id, window, utilisation_pct)

    def spawn_returns_after(self, monkeypatch, task_key, marker):
        """Hold the node's spawn() of *task_key*'s first process until *marker*
        is in its stream: the child writes before the spawn returns, as a slow
        Windows runner made it do (p12-design-gate §31)."""
        from archeus.node.local import LocalNode
        real = LocalNode.spawn

        def late(node, adapter, spec, *, isolated, resume_state=None):
            handle = real(node, adapter, spec, isolated=isolated, resume_state=resume_state)
            contract = spec.task_contract
            if contract.get('key') == task_key and not contract.get('continuation'):
                stream = paths.ExecPaths(spec.execution_id).stream
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline and not (
                        os.path.exists(stream) and marker in open(stream, 'rb').read()):
                    time.sleep(0.01)
            return handle
        monkeypatch.setattr(LocalNode, 'spawn', late)

    def provider_session(self, harness_id, turns, ref=None):
        """A session the user started in a fake session harness themselves (P12):
        its provider transcript, with these (role, text) turns. Returns its ref."""
        from archeus.harnesses.sessions import FakeSessions
        ref = ref or 'user-' + os.urandom(6).hex()
        FakeSessions(harness_id).write(ref, turns)
        return ref

    def drop_provider_session(self, harness_id, ref):
        """The provider session is gone (its transcript deleted)."""
        from archeus.harnesses.sessions import FakeSessions
        os.remove(FakeSessions(harness_id).path(ref))

    def launches(self):
        """Every terminal a judge Core was asked to open, oldest first."""
        return JudgeTerminal(paths.archeus_home()).launches()

    def advance(self, seconds):
        """Move fake time forward (FakeClock)."""
        self._pending('the fake clock', 'P10')

    def restart_core(self, *, kill=True):
        """Kill (or stop) Core and start it again on the same ARCHEUS_HOME.
        In-process, a kill drops queued commands and closes without draining;
        a real process kill is tests/v1/integration's (a child process)."""
        if not hasattr(self.client, '_restart'):
            self._pending('Core restarts for this binding', 'P3.5')
        self.client._restart(kill=kill)

    def fixture_repo(self, name):
        """A throwaway git repository from tests/v1/fixtures/repos/<name>,
        registered as a project through the contract (`create_project`, then
        `declare_constraint` for each entry of its `constraints.json`), and
        returned only once Core has assessed its first revision — so a
        scenario always starts from an evaluated baseline."""
        repo = FixtureRepo.create(name, os.path.dirname(paths.archeus_home()))
        project = self.client.create_project(name=name, root_paths=[repo.path])
        repo.project_id = project['project']['id']
        repo.repository_id = project['repositories'][0]['id']
        for c in FixtureRepo.constraints(name):
            self.client.declare_constraint(project_id=repo.project_id, **c)
        self.assessed(repo)
        return repo

    def assessed(self, repo):
        """Wait until *repo*'s assessment is of its current HEAD."""
        def done():
            st = self.client.status(project_id=repo.project_id)
            (r,) = [x for p in st['projects'] for x in p['repositories']
                    if x['id'] == repo.repository_id]
            return (r['architecture_state'] in ('CONSISTENT', 'DRIFTED')
                    and r['last_revision'] == repo.head())
        done.__name__ = 'the assessment of %s at HEAD' % repo.path
        return wait_for(done)

    def device(self, name, scopes):
        """A paired client's own client (its token, its scopes), paired through
        the real P15 routes. Credentials exist only over HTTP: the in-process
        binding has none to pair, so a scenario that needs one skips there."""
        if not hasattr(self.client, '_pair'):
            pytest.skip('paired clients exist only over the http binding')
        return self.client._pair(name, scopes)

    def revoke(self, device):
        self.client._revoke(device)

    def principal_client(self, kind):
        """A client acting as a non-user principal (brain, execution, …),
        on the same Core (P9)."""
        return self.client._principal_client(kind)

    def estop_without_core(self):
        """Kill Core, leave it down, and run `archeus estop` (P20 slice A).
        Returns what the command said."""
        if not hasattr(self.client, '_stop_core'):
            self._pending('stopping Core for this binding', 'P20')
        import contextlib
        import io
        from archeus.cli import main
        self.client._stop_core()
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = main.estop()
        assert code == 0, said.getvalue()
        return said.getvalue()

    def http_get(self, path):
        """A raw authenticated GET; only the HTTP binding has a wire to send it on."""
        if not hasattr(self.client, '_http_get'):
            pytest.skip('raw HTTP exists only over the http binding')
        return self.client._http_get(path)

    def device_token(self):
        if not hasattr(self.client, 'token'):
            pytest.skip('device tokens exist only over the http binding')
        return self.client.token

    def gui(self):
        """The SPA driven by Playwright against this Core (P16). Only the HTTP
        binding has a Core to open it on; without Playwright or a built SPA it
        skips, unless ARCHEUS_E2E=1 makes that a failure (the v1-client job)."""
        tc = getattr(self.client, 'core', None)
        if tc is None:
            pytest.skip('the SPA exists only over the http binding')
        return SpaDriver(tc)

    def tui(self):
        """The V1 TUI against this Core (P17), over the HTTP binding only: it is
        a client of the HTTP API and the in-process binding has no server."""
        tc = getattr(self.client, 'core', None)
        if tc is None:
            pytest.skip('the TUI exists only over the http binding')
        return TuiDriver(tc)

    def cli(self, *argv):
        """`archeus <argv>` run as a user would, against this Core (P19 B11):
        its exit code and what it printed; `status <mission>` also gives the
        state it printed."""
        import contextlib
        import io
        from archeus.cli import main as cli
        if getattr(self.client, 'core', None) is None:
            pytest.skip('the CLI is a client of the HTTP API only')
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        got = {'exit': code, 'out': out.getvalue(), 'err': err.getvalue()}
        if argv[:1] == ('status',) and len(argv) == 2 and code == 0:
            got['state'] = got['out'].split(': ', 1)[1].split(' ', 1)[0]
        return got

    def fixture_legacy_home(self, name):
        from v1.legacy_home import LegacyHome
        assert name == 'two-projects', name
        return LegacyHome()

    def import_legacy(self, legacy_home):
        self._pending('the legacy importer', 'P22')
