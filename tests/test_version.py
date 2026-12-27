"""One version for the release: pyproject.toml, the engine, the web UI and the Mac app agree."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import agentline

ROOT = Path(__file__).parents[1]


def _pyproject_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    return tomllib.loads(text)["project"]["version"]


def _semver(pep440: str) -> str:
    """`1.0.0rc1` -> `1.0.0-rc.1`, the spelling npm and the Mac app use."""
    m = re.fullmatch(r"(\d+\.\d+\.\d+)(?:(a|b|rc)(\d+))?", pep440)
    assert m, pep440
    pre = {"a": "alpha", "b": "beta", "rc": "rc"}.get(m.group(2) or "")
    return m.group(1) + (f"-{pre}.{m.group(3)}" if pre else "")


def test_engine_reads_the_installed_version() -> None:
    assert agentline.__version__ == _pyproject_version()


def test_web_package_matches() -> None:
    pkg = json.loads((ROOT / "web" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "web" / "package-lock.json").read_text(encoding="utf-8"))
    want = _semver(_pyproject_version())
    assert pkg["version"] == want
    assert lock["version"] == want and lock["packages"][""]["version"] == want


@pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None, reason="needs a real bash"
)
def test_mac_app_version_comes_from_pyproject() -> None:
    script = ROOT / "macos" / "scripts" / "app_version.sh"
    out = subprocess.run(["bash", str(script)], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == _semver(_pyproject_version())
