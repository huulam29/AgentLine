"""The durable core stays a library: it never imports a product feature (phase 60).

Every import is checked, also the ones inside functions and under `if TYPE_CHECKING:`, and
relative ones. The product sits on top of the core, never the other way round."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "agentline"
CORE = ("app", "scheduler", "worker", "context", "graph", "states")
FEATURES = (
    "api",
    "assistant",
    "triage",
    "review",
    "chatlink",
    "runchat",
    "issues",
    "costs",
    "live",
    "setup",
    "agents",
    "config",
    "incidents",
)
# known exceptions, each a (core module, feature) pair: keep this list short
ALLOWED = {("worker", "incidents")}  # is_bug(): crash vs. user error when a step raises


def _imports(module: str) -> set[str]:
    return _imports_in((SRC / f"{module}.py").read_text(encoding="utf-8"))


def _imports_in(source: str) -> set[str]:
    """Every `agentline.*` module a top-level module of the package imports."""
    tree = ast.parse(source)
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names if a.name.startswith("agentline")}
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # from . import x / from .x import y
                base = "agentline" + (f".{node.module}" if node.module else "")
            elif node.module and node.module.startswith("agentline"):
                base = node.module
            else:
                continue
            out.add(base)
            if base == "agentline":  # from agentline import setup
                out |= {f"agentline.{a.name}" for a in node.names}
    return out


def _feature(name: str) -> str | None:
    parts = name.split(".")
    if len(parts) > 1 and parts[0] == "agentline" and parts[1] in FEATURES:
        return parts[1]
    return None


@pytest.mark.parametrize("module", CORE)
def test_core_does_not_import_product_features(module: str) -> None:
    bad = sorted(
        name
        for name in _imports(module)
        if (f := _feature(name)) is not None and (module, f) not in ALLOWED
    )
    assert bad == [], f"agentline.{module} imports product feature modules: {bad}"


def test_the_allowed_exceptions_are_still_needed() -> None:
    for module, feature in ALLOWED:
        assert any(_feature(n) == feature for n in _imports(module)), (module, feature)


def test_the_checker_sees_every_import_form() -> None:
    src = (
        "import agentline.api.server\nfrom agentline import setup\nfrom .triage import x\n"
        "def f():\n    from agentline.config import Config\n"
    )
    found = {f for n in _imports_in(src) if (f := _feature(n))}
    assert found == {"api", "setup", "triage", "config"}
