"""Engine messages name Settings pages by the names the web UI shows (phase 69).

Every "Settings → X" / "Settings > X" in the engine's strings (Python, packaged templates and
skills) must start with a tab label of `web/src/components/Settings.tsx`, and none may name a
retired page (Harnesses, Agents, Model sources, Keys, a bare Chat)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "agentline"
SETTINGS_TSX = ROOT / "web" / "src" / "components" / "Settings.tsx"
RETIRED = re.compile(
    r"Settings\s*(?:→|>|->)\s*(?:Harnesses|Agents|Model sources|Keys|Chat(?!\s+apps))\b"
)
PAGE = re.compile(r"Settings\s*(?:→|>|->)\s*([A-Z][A-Za-z]*(?: [a-z][A-Za-z]*)?)")


def _engine_texts() -> list[tuple[Path, str]]:
    out = []
    for p in sorted(SRC.rglob("*")):
        if p.is_file() and p.suffix in (".py", ".yaml", ".yml", ".md", ".toml"):
            out.append((p, p.read_text(encoding="utf-8")))
    return out


def _tab_labels() -> list[str]:
    text = SETTINGS_TSX.read_text(encoding="utf-8")
    block = text[text.index("const TABS") :]
    block = block[: block.index("];")]
    return re.findall(r'label:\s*"([^"]+)"', block)


def test_no_retired_settings_page_names() -> None:
    hits = [
        f"{p.relative_to(ROOT)}:{text.count(chr(10), 0, m.start()) + 1}: {m.group(0)}"
        for p, text in _engine_texts()
        for m in RETIRED.finditer(text)
    ]
    assert not hits, "retired Settings page names:\n" + "\n".join(hits)


def test_settings_pages_named_by_engine_exist_in_the_web_ui() -> None:
    labels = _tab_labels()
    assert "AI tools" in labels and "General" in labels
    bad = []
    for p, text in _engine_texts():
        for m in PAGE.finditer(text):
            name = m.group(1)
            if not any(name == lab or name.startswith(lab + " ") for lab in labels):
                bad.append(f"{p.relative_to(ROOT)}: Settings → {name}")
    assert not bad, f"pages not among {labels}:\n" + "\n".join(sorted(set(bad)))


def test_the_check_catches_an_old_name() -> None:
    assert RETIRED.search("add it under Settings → Harnesses")
    assert RETIRED.search("(Settings > Chat)")
    assert not RETIRED.search("Settings > Chat apps")
