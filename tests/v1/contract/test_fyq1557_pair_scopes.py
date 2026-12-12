"""fyq1557 (Qwen T-2755 #7, #10): the pair-start contract offers only the scopes Core grants a
paired client (auth.PAIR_SCOPES), and the SPA leaves the grant to Core's default instead of
restating the list, so a change to PAIR_SCOPES cannot turn Start pairing into a 400."""
import pathlib

from archeus.api import auth, schemas

ROOT = pathlib.Path(__file__).resolve().parents[3]


def test_the_pair_start_enum_is_the_pair_scopes():
    assert schemas.PAIR_START['properties']['scopes']['items']['enum'] == list(auth.PAIR_SCOPES)


def test_the_spa_does_not_restate_the_pair_scopes():
    src = (ROOT / 'clients/app/src/surfaces/Control.tsx').read_text(encoding='utf-8')
    call = src[src.index('api.pairStart('):]
    call = call[:call.index('\n')]
    assert "scopes: ['observe'" not in call, call
