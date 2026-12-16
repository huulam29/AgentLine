"""macos/scripts/sign_and_notarize.sh: refuses without settings, signs inside out, dry run."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "macos" / "scripts" / "sign_and_notarize.sh"

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS signing tools")

PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>Agentline</string>
<key>CFBundleShortVersionString</key><string>1.0.0-rc.1</string>
</dict></plist>
"""


def _a_loadable_module() -> Path:
    """A real Mach-O bundle (not an executable): an installed extension module."""
    found = sorted(Path(sysconfig.get_path("platlib")).glob("*/*.so"))
    if not found:
        pytest.skip("no extension module to copy")
    return found[0]


def _fake_app(base: Path) -> Path:
    """A bundle shaped like build_app.sh's, with real Mach-O files: executables are copies of
    /bin/ls, libraries copies of an extension module."""
    app = base / "with space" / "Agentline.app"
    contents = app / "Contents"
    py = contents / "Resources" / "backend" / "python"
    module = _a_loadable_module()
    macho = {
        contents / "MacOS" / "Agentline": Path("/bin/ls"),
        py / "bin" / "python3.12": Path("/bin/ls"),
        py / "lib" / "libpython3.12.dylib": module,
        py / "lib" / "python3.12" / "lib-dynload" / "_ctypes.so": module,
        py / "lib" / "python3.12" / "site-packages" / "pydantic_core" / "_core.so": module,
    }
    for f, src in macho.items():
        f.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, f)
    (py / "bin" / "python3").symlink_to("python3.12")
    (py / "lib" / "python3.12" / "os.py").write_text("# not code to sign\n")
    (contents / "Info.plist").write_text(PLIST)
    return app


def _run(args: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    full = {k: v for k, v in os.environ.items() if not k.startswith("AGENTLINE_")}
    full.update(env or {})
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, env=full)


SETTINGS = {
    "AGENTLINE_SIGN_IDENTITY": "Developer ID Application: Test (ABCDE12345)",
    "AGENTLINE_NOTARY_PROFILE": "test-profile",
}


def test_refuses_without_the_settings(tmp_path: Path) -> None:
    app = _fake_app(tmp_path)
    for env in ({}, {"AGENTLINE_SIGN_IDENTITY": "x"}, {"AGENTLINE_NOTARY_PROFILE": "y"}):
        r = _run(["--dry-run", "--app", str(app)], env)
        assert r.returncode == 2
        assert "AGENTLINE_SIGN_IDENTITY" in r.stderr and "AGENTLINE_NOTARY_PROFILE" in r.stderr
        assert r.stdout == ""


def test_lists_nested_code_deepest_first(tmp_path: Path) -> None:
    app = _fake_app(tmp_path)
    r = _run(["--list", "--app", str(app)], SETTINGS)
    assert r.returncode == 0, r.stderr
    rel = [str(Path(p).relative_to(app)) for p in r.stdout.splitlines()]
    py = "Contents/Resources/backend/python/"
    assert rel == [
        py + "lib/python3.12/site-packages/pydantic_core/_core.so",
        py + "lib/python3.12/lib-dynload/_ctypes.so",
        py + "bin/python3.12",
        py + "lib/libpython3.12.dylib",
    ]


def test_dry_run_prints_every_step_and_changes_nothing(tmp_path: Path) -> None:
    app = _fake_app(tmp_path)
    before = sorted(p.name for p in app.parent.iterdir())
    r = _run(["--dry-run", "--app", str(app)], SETTINGS)
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    cmds = [ln for ln in lines if ln.startswith("+ ")]
    signs = [c for c in cmds if c.startswith("+ codesign --force")]
    # four nested files, then the app itself, last
    assert len(signs) == 5
    assert signs[-1].endswith("with\\ space/Agentline.app")
    assert all("--options runtime" in s and "--timestamp" in s for s in signs)
    with_ents = [s for s in signs if "--entitlements" in s]
    assert len(with_ents) == 1 and "python3.12" in with_ents[0]
    order = [
        next(i for i, c in enumerate(cmds) if c.startswith(p))
        for p in (
            "+ codesign --force",
            "+ ditto",
            "+ xcrun notarytool submit",
            "+ xcrun stapler staple",
            "+ spctl -a -vv",
        )
    ]
    assert order == sorted(order)
    submit = next(c for c in cmds if c.startswith("+ xcrun notarytool submit"))
    assert "--keychain-profile test-profile --wait" in submit
    assert any(c.startswith("+ codesign --verify --deep --strict") for c in cmds)
    assert sorted(p.name for p in app.parent.iterdir()) == before


def test_dry_run_dmg(tmp_path: Path) -> None:
    app = _fake_app(tmp_path)
    r = _run(["--dry-run", "--dmg", "--app", str(app)], SETTINGS)
    assert r.returncode == 0, r.stderr
    assert "+ hdiutil create" in r.stdout
    assert "Agentline-1.0.0-rc.1.dmg" in r.stdout
    assert "context:primary-signature" in r.stdout
