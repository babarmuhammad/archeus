"""R52 hunt probes (pv20-fyq77) for `archeus/core/redact.py` and the home-shape
scrub in `archeus/core/homes.py`: secret shapes and user-profile shapes that the
scrubbers let through. Strict xfail: each probe fails under `--runxfail` for the
reason in its marker. Secret-shaped values are built at runtime from fragments,
so no literal secret sits in this file.
"""

import pytest

from archeus.core import homes as H
from archeus.core import redact

S = 'Qx9Lm2Pz' + '7Rt4Vb8Nw3Kd'


@pytest.mark.xfail(strict=True, reason='redact._KEYED names no passphrase, so a passphrase '
                   'value is kept in plain, JSON and long-flag form')
def test_a_passphrase_value_is_redacted_in_every_shape():
    for text in ('passphrase: ' + S, 'passphrase=' + S, '{"passphrase": "' + S + '"}',
                 '--passphrase ' + S):
        assert S not in redact.redact(text), text


@pytest.mark.xfail(strict=True, reason='redact._PARTS lists no hf_, dckr_pat_, dop_v1_, shpat_ '
                   'or sbp_ token prefix, so these tokens are kept')
def test_a_vendor_token_with_an_unambiguous_prefix_is_redacted():
    for text in ('hf_' + S, 'dckr_pat_' + S, 'dop_v1_' + S.lower(), 'shpat_' + S.lower(),
                 'sbp_' + S):
        assert redact.redact(text) == '[redacted]', text


@pytest.mark.xfail(strict=True, reason='homes._SHAPE matches C:\\Users and /home only, so the '
                   'macOS /Users/<name> profile path is kept by scrub_shape')
def test_a_macos_profile_path_is_scrubbed_by_the_shape_rule():
    assert 'ada' not in H.scrub_shape('failed at /' + 'Users/ada/proj/x.py')


@pytest.mark.xfail(strict=True, reason='redact does not fold full-width characters, so a '
                   'full-width equals sign (U+FF1D) hides a password value')
def test_a_fullwidth_equals_sign_does_not_hide_a_password():
    assert S not in redact.redact('password\uff1d' + S)


@pytest.mark.xfail(strict=True, reason='redact has no bare pwd name at the start of a string '
                   'or after a quote, so a pwd key or pwd= value is kept')
def test_a_pwd_key_is_redacted():
    for text in ('pwd=' + S, '{"pwd": "' + S + '"}'):
        assert S not in redact.redact(text), text


@pytest.mark.xfail(strict=True, reason='redact has no xai-, pplx-, pypi-, ya29. or telegram '
                   'bot-id shape: each would also match prose, so the list is an owner call')
def test_a_provider_token_with_a_common_prefix_is_redacted():
    for text in ('xai-' + S, 'pplx-' + S, 'pypi-AgEI' + S, 'ya29.' + S):
        assert redact.redact(text) == '[redacted]', text
