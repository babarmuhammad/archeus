"""fyq691 (T-2509 F4/F5): the curly-quote and dash folds stay where the value is.

F4: the residue pass must not fold a curly quote that is ordinary prose after a
mask. F5: a `-p` flag spelt with a dash look-alike (en dash) still opens its
value, so its curly-quoted secret is masked whole.
"""
import pytest

from archeus.core.redact import redact


@pytest.mark.xfail(strict=True, reason='OWNER: the residue pass folds every curly quote so a '
                   'mysql value closes (test_fyq678); narrowing it over-redacts prose glued to a '
                   'mask (T-2509 F4). Needs the owner call on the quote rule')
def test_residue_pass_keeps_curly_quoted_prose_glued_to_a_mask():
    out = redact('pwd=x\\y“b c”')
    assert 'b c' in out


def test_an_en_dash_mysql_flag_masks_a_curly_quoted_secret_with_a_space():
    out = redact('mysql --user=u –p“secret phrase” db')
    assert 'secret' not in out and 'phrase' not in out
