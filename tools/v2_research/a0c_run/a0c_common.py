"""Shared by the V2-A0c probe scripts: the product CSP arms (Q2) and the run guard (Q2 fetch, Q5).

Stdlib only, so the tests can import it without Qt. The product CSP is read from archeus/api/auth.py, never copied.
"""
import ast
import os
import sys

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
AUTH_PY = os.path.join(REPO_ROOT, "archeus", "api", "auth.py")


def product_csp():
    with open(AUTH_PY, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "CSP" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("no CSP in archeus/api/auth.py")


def _script_src_index(csp):
    # fyq1582: the directive is found by its name, not by a substring of the whole policy
    for i, directive in enumerate(csp.split(";")):
        if directive.split()[:1] == ["script-src"]:
            return i
    return None


def arm_csp(arm):
    base = product_csp()
    if arm == "a":
        anchor = "script-src 'self'"
        parts = base.split(";")
        i = _script_src_index(base)
        if i is None or parts[i].split()[:2] != ["script-src", "'self'"]:
            raise SystemExit(
                "refused: the product CSP has no arm a anchor \"%s\", so arm a would equal arm b "
                "and the CSP experiment would measure nothing" % anchor
            )
        if "'wasm-unsafe-eval'" in parts[i].split():
            raise SystemExit(
                "refused: script-src already has 'wasm-unsafe-eval', so arm a would equal arm b "
                "and a second copy would change nothing"
            )
        parts[i] = parts[i].replace(anchor, anchor + " 'wasm-unsafe-eval'", 1)
        return ";".join(parts)
    if arm == "b":
        return base
    raise SystemExit("arm must be a or b")


def _inside(path, root):
    path = os.path.normcase(os.path.realpath(path))
    root = os.path.normcase(os.path.realpath(root))
    return path == root or path.startswith(root + os.sep)


def check_run(destination):
    """Refuse before any effect: destination inside the repo, or an interpreter not in a venv outside the repo."""
    if _inside(destination, REPO_ROOT):
        raise SystemExit("refused: destination is inside the repository: %s" % destination)
    if sys.prefix == sys.base_prefix:
        raise SystemExit("refused: run from a virtual environment outside the repository, not the system Python")
    if _inside(sys.prefix, REPO_ROOT):
        raise SystemExit("refused: the interpreter's virtual environment is inside the repository")
