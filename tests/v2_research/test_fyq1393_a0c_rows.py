"""Pins for the three Codex r81 rows on the V2-A0c probes (card fyq1393). Stdlib only: no Qt, no network, no window."""
import ast
import importlib
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
RUN = REPO / "tools" / "v2_research" / "a0c_run"
sys.path.insert(0, str(RUN))


def _common():
    return importlib.import_module("a0c_common")


def _product_csp():
    tree = ast.parse((REPO / "archeus" / "api" / "auth.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "CSP" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError("no CSP in archeus/api/auth.py")


def _outside_venv(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "venv"))
    monkeypatch.setattr(sys, "base_prefix", str(tmp_path / "base"))


def _no_network(monkeypatch, mod):
    def reached(*_args, **_kwargs):
        raise RuntimeError("reached network: the guard let it through")
    monkeypatch.setattr(mod, "get", reached)


# r81-1: the Q2 arms must carry the product CSP and differ only by 'wasm-unsafe-eval'.
def test_r81_1_arms_are_product_csp_varying_only_wasm():
    product = _product_csp()
    assert "default-src 'self'" in product and "connect-src 'self'" in product
    common = _common()
    assert common.arm_csp("b") == product
    assert common.arm_csp("a") == product.replace("script-src 'self'", "script-src 'self' 'wasm-unsafe-eval'", 1)


def test_r81_1_q2_run_takes_arms_from_shared_helper():
    text = (RUN / "q2_run.py").read_text(encoding="utf-8")
    assert "arm_csp(arm)" in text
    assert 'CSP = {"a"' not in text


# r81-2: refuse a destination inside the repo and a non-venv or in-repo interpreter, before any effect.
def test_r81_2_refuses_system_interpreter(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "prefix", sys.base_prefix)
    fetch = importlib.import_module("q2_fetch")
    _no_network(monkeypatch, fetch)
    with pytest.raises(SystemExit, match="virtual environment outside the repository"):
        fetch.main(str(tmp_path / "dl"))
    assert not (tmp_path / "dl").exists()


def test_r81_2_refuses_venv_inside_repo(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "prefix", str(REPO / ".venv-fyq1393-probe"))
    monkeypatch.setattr(sys, "base_prefix", str(tmp_path / "base"))
    fetch = importlib.import_module("q2_fetch")
    _no_network(monkeypatch, fetch)
    with pytest.raises(SystemExit, match="interpreter's virtual environment is inside the repository"):
        fetch.main(str(tmp_path / "dl"))


def test_r81_2_refuses_repo_destination(monkeypatch, tmp_path):
    _outside_venv(monkeypatch, tmp_path)
    fetch = importlib.import_module("q2_fetch")
    _no_network(monkeypatch, fetch)
    target = REPO / "tools" / "fyq1393-should-not-exist"
    assert not target.exists()
    with pytest.raises(SystemExit, match="destination is inside the repository"):
        fetch.main(str(target))
    with pytest.raises(SystemExit, match="destination is inside the repository"):
        fetch.fetch_pinned(str(target), "1.22.0")
    assert not target.exists()


def test_r81_2_allows_outside_venv_and_outside_destination(monkeypatch, tmp_path):
    _outside_venv(monkeypatch, tmp_path)
    fetch = importlib.import_module("q2_fetch")
    _no_network(monkeypatch, fetch)
    with pytest.raises(RuntimeError, match="reached network"):
        fetch.main(str(tmp_path / "dl"))


def test_r81_2_q5_refuses_without_no_call_confirmed(monkeypatch, tmp_path):
    _outside_venv(monkeypatch, tmp_path)
    measure = importlib.import_module("q5_measure")
    with pytest.raises(SystemExit, match="--no-call-confirmed"):
        measure.main(str(tmp_path / "q5.json"))
    assert not (tmp_path / "q5.json").exists()


def test_r81_2_q5_refuses_repo_output_and_system_interpreter(monkeypatch, tmp_path):
    measure = importlib.import_module("q5_measure")
    _outside_venv(monkeypatch, tmp_path)
    with pytest.raises(SystemExit, match="destination is inside the repository"):
        measure.main(str(REPO / "fyq1393-q5.json"), no_call_confirmed=True)
    monkeypatch.setattr(sys, "prefix", sys.base_prefix)
    with pytest.raises(SystemExit, match="virtual environment outside the repository"):
        measure.main(str(tmp_path / "q5.json"), no_call_confirmed=True)


# r81-3: footprint against 700 MB, window timing INCONCLUSIVE without a paint or expose event, verdicts apart.
def test_r81_3_footprint_limit_is_700_mb():
    judge = importlib.import_module("q5_measure").judge
    assert judge(699.9, [{"first_paint_s": 2.0}])[0].startswith("PASS")
    assert judge(700.0, [{"first_paint_s": 2.0}])[0].startswith("FAIL")


def test_r81_3_timing_inconclusive_without_paint():
    judge = importlib.import_module("q5_measure").judge
    assert judge(649.4, [{"load_finished_s": 0.9}, {"first_paint_s": None}])[1].startswith("INCONCLUSIVE")


def test_r81_3_timing_uses_first_paint_only():
    judge = importlib.import_module("q5_measure").judge
    assert judge(100.0, [{"first_paint_s": 0.5}] * 3)[1].startswith("PASS")
    assert judge(100.0, [{"first_paint_s": 4.0}] * 3)[1].startswith("FAIL")


def test_r81_3_footprint_verdict_reported_apart_from_timing():
    judge = importlib.import_module("q5_measure").judge
    footprint, timing = judge(800.0, [{"first_paint_s": None}])
    assert footprint.startswith("FAIL") and timing.startswith("INCONCLUSIVE")


def test_a_timing_pass_needs_every_warm_run_painted_codex_delta38():
    from q5_measure import judge
    runs = [{"first_paint_s": 1.0}, {"error": 1}, {"error": 1}]
    assert judge(100.0, runs)[1].startswith("INCONCLUSIVE")


def test_the_footprint_gate_counts_shiboken6_codex_delta38():
    import q5_measure
    src = open(q5_measure.__file__, encoding="utf-8").read()
    assert 'judge(sizes["PySide6_MB"] + sizes["shiboken6_MB"], warm)' in src
