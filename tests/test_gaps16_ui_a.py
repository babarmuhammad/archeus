from claude_sessions import automode
from claude_sessions import config as _c
from claude_sessions import ui


class _Queue:
    def __init__(self, values):
        self.values = list(values)
        self.titles = []

    def __call__(self, items, title, *a, **k):
        self.titles.append(title)
        return self.values.pop(0)


def _accounts(monkeypatch, tmp_path, n=1):
    dirs = []
    for i in range(n):
        d = tmp_path / f'acct{i}'
        d.mkdir(exist_ok=True)
        dirs.append((f'acct{i}', str(d)))
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: list(dirs))
    return dirs


def _flashes(monkeypatch):
    calls = []
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: calls.append((msg, k)))
    return calls


def _no_text(monkeypatch):
    def boom(*a, **k):
        raise AssertionError('text_input must not be called')

    monkeypatch.setattr(ui, 'text_input', boom)


def test_automode_env_blank_and_pipe_split(monkeypatch, tmp_path):
    dirs = _accounts(monkeypatch, tmp_path)
    shown = []
    monkeypatch.setattr(automode, 'environment',
                        lambda d=None: ['$defaults', 'trust a', 'trust b'])
    monkeypatch.setattr(ui, 'text_input',
                        lambda p, default='': shown.append(default) or inputs.pop(0))
    sets = []
    monkeypatch.setattr(automode, 'set_environment',
                        lambda entries, d=None: sets.append((entries, d)) or (True, 'ok'))
    _flashes(monkeypatch)
    inputs = ['']
    monkeypatch.setattr(ui, 'menu', _Queue([(('acct', *dirs[0])), 'env', 'back']))

    ui._automode_menu()
    assert shown == ['trust a | trust b']
    assert sets == [([''], dirs[0][1])]

    inputs = ['alpha | beta |']
    monkeypatch.setattr(ui, 'menu', _Queue([(('acct', *dirs[0])), 'env', 'back']))
    ui._automode_menu()
    assert sets[-1] == (['alpha', 'beta', ''], dirs[0][1])


def test_automode_env_escape_writes_nothing(monkeypatch, tmp_path):
    dirs = _accounts(monkeypatch, tmp_path)
    monkeypatch.setattr(automode, 'environment', lambda d=None: [])
    monkeypatch.setattr(ui, 'text_input', lambda *a, **k: None)
    sets = []
    monkeypatch.setattr(automode, 'set_environment',
                        lambda *a, **k: sets.append(a) or (True, 'ok'))
    flashes = _flashes(monkeypatch)
    monkeypatch.setattr(ui, 'menu', _Queue([('acct', *dirs[0]), 'env', 'back']))

    ui._automode_menu()
    assert sets == []
    assert flashes == []


def test_automode_mode_unset_and_escape(monkeypatch, tmp_path):
    dirs = _accounts(monkeypatch, tmp_path)
    writes = []
    monkeypatch.setattr(automode, 'set_default_mode',
                        lambda mode, d=None: writes.append((mode, d)) or (True, 'set'))
    flashes = _flashes(monkeypatch)
    _no_text(monkeypatch)

    monkeypatch.setattr(ui, 'menu', _Queue([('acct', *dirs[0]), 'mode', '__unset__', 'back']))
    ui._automode_menu()
    assert writes == [('', dirs[0][1])]

    monkeypatch.setattr(ui, 'menu', _Queue([('acct', *dirs[0]), 'mode', 'acceptEdits', 'back']))
    ui._automode_menu()
    assert writes[-1] == ('acceptEdits', dirs[0][1])

    monkeypatch.setattr(ui, 'menu', _Queue([('acct', *dirs[0]), 'mode', None, 'back']))
    ui._automode_menu()
    assert len(writes) == 2
    assert len(flashes) == 2


def test_automode_reset_flash(monkeypatch, tmp_path):
    dirs = _accounts(monkeypatch, tmp_path)
    resets = []
    monkeypatch.setattr(automode, 'reset',
                        lambda d=None: resets.append(d) or (False, 'nope'))
    flashes = _flashes(monkeypatch)
    _no_text(monkeypatch)
    monkeypatch.setattr(ui, 'menu', _Queue([('acct', *dirs[0]), 'reset', 'back']))
    monkeypatch.setattr(ui, 'confirm', lambda *a, **k: True)

    ui._automode_menu()
    assert resets == [dirs[0][1]]
    assert flashes == [('nope', {'ok': False, 'secs': 2})]


def test_automode_label_agree_mixed_empty(monkeypatch, tmp_path):
    dirs = _accounts(monkeypatch, tmp_path, n=2)
    modes = {}
    monkeypatch.setattr(automode, 'default_mode', lambda d=None: modes[d])

    monkeypatch.setattr(_c, 'all_config_dirs', lambda: list(dirs))
    modes.update({dirs[0][1]: 'acceptEdits', dirs[1][1]: 'acceptEdits'})
    assert ui._automode_label() == 'acceptEdits'

    modes.update({dirs[0][1]: 'plan', dirs[1][1]: 'acceptEdits'})
    assert ui._automode_label() == 'mixed (2)'

    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [])
    assert ui._automode_label() == 'mixed (0)'


def test_automode_label_inherit_counts_as_mode(monkeypatch, tmp_path):
    dirs = _accounts(monkeypatch, tmp_path, n=2)
    modes = {dirs[0][1]: None, dirs[1][1]: ''}
    monkeypatch.setattr(automode, 'default_mode', lambda d=None: modes[d])

    assert ui._automode_label() == '(inherit)'

    modes[dirs[1][1]] = 'plan'
    assert ui._automode_label() == 'mixed (2)'


def test_automode_label_unavailable_on_error(monkeypatch):
    def boom():
        raise OSError('gone')

    monkeypatch.setattr(_c, 'all_config_dirs', boom)
    assert ui._automode_label() == 'unavailable'


def test_automode_menu_back_returns(monkeypatch, tmp_path):
    _accounts(monkeypatch, tmp_path)
    reads = []
    monkeypatch.setattr(_c, 'all_config_dirs',
                        lambda: reads.append(1) or [])
    monkeypatch.setattr(ui, 'menu', _Queue(['back']))
    ui._automode_menu()
    assert reads == [1]

    dirs = _accounts(monkeypatch, tmp_path)
    monkeypatch.setattr(_c, 'all_config_dirs',
                        lambda: reads.append(1) or list(dirs))
    monkeypatch.setattr(automode, 'default_mode', lambda d=None: 'plan')
    monkeypatch.setattr(automode, 'environment', lambda d=None: [])
    monkeypatch.setattr(ui, 'menu', _Queue([None]))
    ui._automode_menu()
    assert len(reads) == 2


def test_automode_rules_pager_both_sources(monkeypatch, tmp_path):
    _accounts(monkeypatch, tmp_path)
    monkeypatch.setattr(automode, 'default_mode', lambda d=None: 'plan')
    monkeypatch.setattr(automode, 'environment', lambda d=None: [])
    monkeypatch.setattr(automode, 'config_json', lambda d=None: (True, {'a': 1}))
    monkeypatch.setattr(automode, 'defaults_json', lambda d=None: (False, 'boom'))
    pages = []
    monkeypatch.setattr(ui, 'pager',
                        lambda crumbs, lines, *a, **k: pages.append((crumbs, lines)))
    monkeypatch.setattr(ui, 'menu', _Queue([('rules', 'config', ''),
                                            ('rules', 'defaults', ''), None]))

    ui._automode_menu()
    assert pages == [((ui.WORDMARK, 'AUTO MODE', 'CONFIG'), ['{', '  "a": 1', '}']),
                     ((ui.WORDMARK, 'AUTO MODE', 'DEFAULTS'), ['boom'])]


def test_automode_what_back_no_write(monkeypatch, tmp_path):
    dirs = _accounts(monkeypatch, tmp_path)
    touched = []
    for name in ('set_default_mode', 'set_environment', 'reset'):
        monkeypatch.setattr(automode, name,
                            lambda *a, _n=name, **k: touched.append(_n) or (True, ''))
    monkeypatch.setattr(automode, 'default_mode', lambda d=None: 'plan')
    monkeypatch.setattr(automode, 'environment', lambda d=None: [])
    flashes = _flashes(monkeypatch)
    _no_text(monkeypatch)
    monkeypatch.setattr(ui, 'menu', _Queue([('acct', *dirs[0]), None,
                                            ('acct', *dirs[0]), 'back', 'back']))

    ui._automode_menu()
    assert touched == []
    assert flashes == []
