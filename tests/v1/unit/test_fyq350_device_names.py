from archeus.core.execution import command_allowlist
from claude_sessions import store

DEVICES = ('CLOCK$', 'CONIN$', 'CONOUT$')


def test_store_device_list_has_the_clock_and_console_devices():
    for name in DEVICES:
        assert name in store._DEVICE_NAMES


def test_allowlist_device_list_has_the_clock_and_console_devices():
    for name in DEVICES:
        assert name in command_allowlist._DEVICE_NAMES
