"""fyq1557 (Qwen T-2755 #7, #10): the SPA leaves the default grant to Core instead of restating
it, so a change to auth.PAIR_SCOPES cannot turn Start pairing into a 400. Since fyq1815 (Q505)
the contract offers every scope, `admin` among them, asked for by name."""
import pathlib

from archeus.api import auth, schemas

ROOT = pathlib.Path(__file__).resolve().parents[3]


def test_the_pair_start_enum_is_every_scope_and_the_default_has_no_admin():
    assert schemas.PAIR_START['properties']['scopes']['items']['enum'] == list(auth.SCOPES)
    assert 'admin' not in auth.PAIR_SCOPES


def test_the_spa_does_not_restate_the_pair_scopes():
    src = (ROOT / 'clients/app/src/surfaces/Control.tsx').read_text(encoding='utf-8')
    call = src[src.index('api.pairStart('):]
    call = call[:call.index('\n')]
    assert "scopes: ['observe'" not in call, call
