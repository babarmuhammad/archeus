"""fyq778 (Qwen T-9340 #2): the `status` docstring claimed there is no `/v1/status`
route. The route exists (routes.py, generated in cli/_api.py), so the text must not say so."""

from archeus.cli import main


def test_the_status_docstring_does_not_deny_the_status_route():
    doc = ' '.join((main.__doc__ or '').split())
    assert 'there is no `/v1/status` route' not in doc
