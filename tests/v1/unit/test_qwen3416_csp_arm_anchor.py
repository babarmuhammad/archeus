"""T-3416 (r71 triage of T-2719 F7): arm_csp("a") must fail when the arm-a anchor is missing.

Stdlib only: no Qt, no network, no window. The module is imported by adding its folder to sys.path,
the way the existing a0c tests do.
"""
import importlib
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[3]
RUN = REPO / "tools" / "v2_research" / "a0c_run"
ANCHOR = "script-src 'self'"


def _common():
    if str(RUN) not in sys.path:
        sys.path.insert(0, str(RUN))
    return importlib.import_module("a0c_common")


def _messages(err):
    return " ".join(str(a) for a in err.value.args)


# The red case: a product CSP with no arm-a anchor must stop the run, not silently equal arm b.
def test_arm_a_raises_systemexit_when_anchor_is_missing(monkeypatch):
    mod = _common()
    monkeypatch.setattr(mod, "product_csp", lambda: "default-src 'self'")
    with pytest.raises(SystemExit) as err:
        mod.arm_csp("a")
    msg = _messages(err)
    assert ANCHOR in msg, "the error must name the missing anchor, got: %r" % msg


def test_arm_a_never_returns_when_the_anchor_is_missing(monkeypatch):
    mod = _common()
    monkeypatch.setattr(mod, "product_csp", lambda: "default-src 'self'")
    try:
        result = mod.arm_csp("a")
    except SystemExit:
        return
    raise AssertionError("arm_csp('a') returned without failing: %r" % (result,))


# The control arms must keep their behaviour with the real product CSP.
def test_arm_a_still_adds_wasm_unsafe_eval_with_the_real_csp():
    mod = _common()
    product = mod.product_csp()
    assert ANCHOR in product, "the product CSP lost the arm-a anchor"
    out = mod.arm_csp("a")
    assert out != product
    assert ANCHOR + " 'wasm-unsafe-eval'" in out
    assert out.count("'wasm-unsafe-eval'") == 1


def test_arm_b_is_the_product_csp_unchanged():
    mod = _common()
    assert mod.arm_csp("b") == mod.product_csp()
    assert "'wasm-unsafe-eval'" not in mod.arm_csp("b")


# The control arm must never be the one that stops the run, otherwise a/b are not comparable.
def test_arm_b_is_allowed_even_without_the_anchor(monkeypatch):
    mod = _common()
    monkeypatch.setattr(mod, "product_csp", lambda: "default-src 'self'")
    assert mod.arm_csp("b") == "default-src 'self'"


def test_unknown_arm_is_still_refused():
    mod = _common()
    with pytest.raises(SystemExit):
        mod.arm_csp("c")
