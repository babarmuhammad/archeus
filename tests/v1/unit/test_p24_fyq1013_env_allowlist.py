"""T-2557 F3: the AppContainer env allowlist must match Windows variable names case-insensitively.

Windows keeps the case a variable was set with (os.environ shows 'Path', 'SystemRoot'), so a
case-sensitive match dropped PATH and SYSTEMROOT from every launch spec."""
from archeus.node import appcontainer_spec as spec


def test_windows_spelled_variables_are_kept_and_others_dropped():
    launch = spec.launch_spec(['cli'], 'C:/w', {'Path': 'p', 'SystemRoot': 's', 'Temp': 't',
                                                'SECRET': 'x'})
    assert launch['env'] == {'Path': 'p', 'SystemRoot': 's', 'Temp': 't'}
