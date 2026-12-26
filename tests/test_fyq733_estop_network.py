"""fyq719 extra item: `estop` must say why Core was not reached on a network
fault, the same way it says why a fault in any other arm was not answered."""

from archeus.cli import main


def test_a_network_fault_on_the_e_stop_is_named_on_stderr(monkeypatch, capsys):
    from archeus.cli.tui import client
    from archeus.infra import discovery
    from archeus.node.local import LocalNode
    killed = []

    def no_answer(self, path, body):
        raise client.CoreError(0, 'network', {'why': 'ConnectionRefusedError'})
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', {'pid': 7, 'port': 9}))
    monkeypatch.setattr(discovery, 'read_local_token', lambda: 'tok')
    monkeypatch.setattr(client.Core, 'post', no_answer)
    monkeypatch.setattr(LocalNode, 'estop_without_core',
                        staticmethod(lambda: (killed.append(1) or (['p1'], None))))
    assert main.estop() == 0
    cap = capsys.readouterr()
    assert killed == [1]
    assert 'Core did not answer the e-stop: CoreError: 0 network' in cap.err
    assert 'Core did not confirm the stop' in cap.out
    assert 'Core did not answer the e-stop' not in cap.out
