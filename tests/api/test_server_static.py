from pathlib import Path

from agentline.api.server import default_static


def test_an_installed_package_serves_the_ui_inside_it(tmp_path: Path):
    repo, packaged = tmp_path / "repo-dist", tmp_path / "pkg-web"
    assert default_static(repo, packaged) == packaged
    repo.mkdir()
    (repo / "index.html").write_text("<html></html>", encoding="utf-8")
    assert default_static(repo, packaged) == repo
