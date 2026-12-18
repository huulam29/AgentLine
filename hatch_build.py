"""Put the built web UI (web/dist) into release builds.

Editable installs (uv sync, CI) don't need it and work from a fresh clone. A standard wheel
refuses to build without it, so a release can't ship without the app's pages.
"""

from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict) -> None:
        dist = Path(self.root) / "web" / "dist"
        if self.target_name == "sdist":
            if dist.is_dir():
                build_data["force_include"][str(dist)] = "web/dist"
            return
        if version != "standard":
            return
        if not (dist / "index.html").is_file():
            raise RuntimeError("web/dist is missing: run `cd web && npm ci && npm run build` first")
        build_data["force_include"][str(dist)] = "agentline/web"
