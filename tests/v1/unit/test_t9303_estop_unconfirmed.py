"""T-3176: `estop` must not swallow the exception that stopped it from telling
Core, and must still report a clean emergency stop.

Source slice: `archeus/cli/main.py:489-535` (`estop`), the bare

    except Exception:
        pass

arm (main.py:513-514 before this card; the card's 518-519 numbering was two
lines stale against this checkout) beside `except client.CoreError`, and the
unconfirmed summary lines at the bottom of the function (main.py:531-535). `client.Core.post` turns its own OSError, ValueError
and TimeoutError into `CoreError(0, 'network', ...)`
(`archeus/cli/tui/client.py:205, 224, 231`), so anything that reaches this
`except Exception` is precisely a fault nobody translated: Core answered 200
with a body that is not the shape (`out['stopped']` raises KeyError inside
this very try), or the client itself faulted. Today the arm deletes the only
evidence: no reason, no exception name, nothing on stderr — while the operator
sees "0 process(es) killed" and "Core did not confirm the stop" and an exit
code of 0. The exit code stays 0 (pinned by tests/v1/unit/test_fix_cli_main.py
:17-33: an answer that is not Core's must not skip the local emergency stop,
and must not teach scripts to retry an unconfirmed stop forever); the missing
piece is the reason, on stderr, with the exception's TYPE name surviving
`redact` (an e-stop message must not become the leak channel).

What each probe catches:
 1. test_the_reason_an_unanswered_e_stop_never_reached_the_operator — a plain
    RuntimeError from `post` (a 200 whose body is not the shape, or a fault
    inside the client): exit 0, the local kill still ran, the unconfirmed line
    still on stdout, and the cause (type name and message) now on stderr.
    RED today: cap.err == ''.
 2. test_an_os_error_on_the_way_to_core_is_named_rather_than_swallowed — an
    OSError on the request arm (not the discovery arm at main.py:507-509, not
    the STOP-file arm at 519-524): the fault is named, not swallowed.
    RED today.
 3. test_the_unconfirmed_summary_keeps_its_two_stdout_lines_untouched — GREEN
    pin: on both fault drives the two stdout lines keep their exact text and
    order (the order tests/v1/unit/test_gaps_cli_main.py:73 pins; the prefix
    tests/v1/integration/test_gui_shell.py:329-335 matches), and none of the
    new reason text reaches stdout — an operator piping stdout must not have
    prose mixed into the count (tests/v1/unit/test_gaps_cli_main.py:113 pins a
    not-at-Core run's stdout empty).
 4. test_the_core_error_arm_keeps_its_own_voice_and_the_generic_one_stays_-
    silent — GREEN pin: the `except client.CoreError` arm still prints Core's
    own words (tests/v1/unit/test_gaps_cli_main.py:70-71) and gains no second,
    vaguer voice beside them.

Rig copied from tests/v1/unit/test_gaps_cli_main.py:55-95: discovery is
patched healthy, `client.Core.post` is the fault, `LocalNode.estop_without_core`
records that the local kill ran. Nothing here opens a socket, a process or a
real filesystem.
"""

from archeus.cli import main


def _rig(monkeypatch, post):
    """Core 'running' with a readable token, `post` raising `post`, and a local
    kill that records itself and reports one killed process (['p1'])."""
    from archeus.cli.tui import client
    from archeus.infra import discovery
    from archeus.node.local import LocalNode
    killed = []
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', {'pid': 7, 'port': 9}))
    monkeypatch.setattr(discovery, 'read_local_token', lambda: 'tok')
    monkeypatch.setattr(client.Core, 'post', post)
    monkeypatch.setattr(LocalNode, 'estop_without_core',
                        staticmethod(lambda: (killed.append(1) or (['p1'], None))))
    return killed


def test_the_reason_an_unanswered_e_stop_never_reached_the_operator(monkeypatch, capsys):
    """A fault nobody translated (a 200 whose body is not the shape, or a fault
    inside the client — CoreError is the other arm) lands in the bare
    `except Exception`: today it is deleted, cap.err stays empty. Catchest: the
    reason must reach stderr, the exit code and the local kill must not move."""
    def post(self, path, body):
        raise RuntimeError('the answer was not JSON')
    killed = _rig(monkeypatch, post)
    assert main.estop() == 0                    # unchanged: pinned by test_fix_cli_main.py:17-33
    cap = capsys.readouterr()
    assert killed == [1]                        # the unconfirmed stop still ran here
    assert 'Core did not confirm the stop' in cap.out
    assert 'RuntimeError' in cap.err            # the TYPE name survives redact
    assert 'the answer was not JSON' in cap.err


def test_an_os_error_on_the_way_to_core_is_named_rather_than_swallowed(monkeypatch, capsys):
    """The REQUEST arm dies on an OSError (discovery is patched healthy, so
    this is not estop's token-read branch at main.py:500-502/527-530; the STOP
    file is fine, so not the OSError arm at 523-526): the operator must be
    able to tell the machine the fault is on, today not at all.
    RED today: cap.err == ''."""
    def post(self, path, body):
        raise OSError(111, 'Connection refused')
    killed = _rig(monkeypatch, post)
    assert main.estop() == 0
    cap = capsys.readouterr()
    assert killed == [1]
    assert 'Connection refused' in cap.err


def test_the_unconfirmed_summary_keeps_its_two_stdout_lines_untouched(monkeypatch,
                                                                       capsys):
    """GREEN pin on both fault drives: the two stdout lines keep their exact
    text and their order, and no reason prose lands on stdout beside the
    count."""
    def post_runtime_error(self, path, body):
        raise RuntimeError('the answer was not JSON')

    def post_os_error(self, path, body):
        raise OSError(111, 'Connection refused')
    for post in (post_runtime_error, post_os_error):
        killed = _rig(monkeypatch, post)
        assert main.estop() == 0
        cap = capsys.readouterr()
        assert killed == [1]
        assert 'emergency stop without Core: 1 process(es) killed' in cap.out
        assert 'Core did not confirm the stop' in cap.out
        assert (cap.out.index('emergency stop without Core: 1 process(es) killed')
                < cap.out.index('Core did not confirm the stop'))
        # the reason goes to stderr only: stdout stays the machine-readable count
        assert 'Core did not answer the e-stop' not in cap.out
        assert 'RuntimeError' not in cap.out
        assert 'Connection refused' not in cap.out


def test_the_core_error_arm_keeps_its_own_voice_and_the_generic_one_stays_silent(
        monkeypatch, capsys):
    """GREEN pin: a refused e-stop (CoreError 403 not_permitted) still speaks
    with Core's own words on stderr and does NOT gain the new generic line —
    the specific arm must not have a second, vaguer voice beside it."""
    from archeus.cli.tui import client

    def post(self, path, body):
        raise client.CoreError(403, 'not_permitted', {'why': 'disarmed'})
    killed = _rig(monkeypatch, post)
    assert main.estop() == 0
    cap = capsys.readouterr()
    assert killed == [1]
    assert 'Core did not accept the e-stop' in cap.err
    assert 'Not permitted: disarmed' in cap.err
    assert 'CoreError' not in cap.err
    assert 'Core did not answer the e-stop' not in cap.err
