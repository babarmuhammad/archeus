"""A check's stored name and argv keep no secret from its command line (fyq642)."""
from archeus.core.verification import evidence

SECRET = 'sk-abcdefgh12345678'
RUN = {'output': None, 'exit_code': 0, 'duration_ms': 5, 'output_bytes': 0,
       'truncated': False, 'error': None}


def test_check_of_redacts_a_secret_in_the_name_and_argv():
    check = evidence.check_of('test', 'npm test --token=' + SECRET,
                              ['npm', 'test', '--token=' + SECRET], dict(RUN))
    assert SECRET not in check['name']
    assert len(check['argv']) == 3 and all(SECRET not in a for a in check['argv'])
    assert check['result'] == 'pass'


def test_unrunnable_check_name_redacts_the_command_secret(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path))
    checks = evidence.run_commands(None, str(tmp_path),
                                   [('test', 'no-such-tool-fyq642 --token=' + SECRET)],
                                   verification_id='ver_fyq642', timeout_s=1,
                                   verifier_version='fyq642')
    assert checks and SECRET not in checks[0]['name']
