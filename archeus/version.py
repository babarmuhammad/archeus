"""The installed version. Alone in a module that imports nothing of Archeus, for a
command that must not load Core (`migrate dry-run`)."""


def _version():
    try:
        from importlib.metadata import version
        return version('archeus')
    except Exception:
        return 'dev'


VERSION = _version()
