"""Tests for scripts/build_site.py. They never touch the network."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import build_site  # noqa: E402

_WHEEL_NAME = "dependence_forecastability-9.8.7-py3-none-any.whl"


def _write_wheel(path: Path, name: str, version: str) -> None:
    info = f"{name.replace('-', '_')}-{version}.dist-info"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{info}/METADATA", f"Name: {name}\nVersion: {version}\n\nText\n")
        archive.writestr(f"{info}/licenses/LICENSE", f"Licence of {name}")


@dataclass(frozen=True)
class _Workspace:
    distribution: Path
    site: Path
    cache: Path
    output: Path
    wheel: Path

    def build(self, *, offline: bool = False, allow_untracked: bool = False) -> dict[str, Any]:
        return build_site.assemble_site(
            site_dir=self.site,
            output_dir=self.output,
            cache_dir=self.cache,
            wheel=self.wheel,
            commit="0" * 40,
            dirty=False,
            offline=offline,
            allow_untracked=allow_untracked,
        )

    def check(self) -> None:
        build_site.check_site(self.output, self.site / build_site.RUNTIME_LOCK_NAME)


@pytest.fixture
def workspace(tmp_path: Path) -> _Workspace:
    """Create a fake distribution, a page, its lock, and a fake project wheel."""
    distribution = tmp_path / "distribution"
    distribution.mkdir()
    packages: dict[str, dict[str, Any]] = {}
    # The real lock file spells dependencies differently from its own keys.
    dependencies = {"pydantic": ["pydantic_core"]}
    for name in (*build_site.PACKAGES, "pydantic-core", "not-requested"):
        file_name = f"{name.replace('-', '_')}-1.0-py3-none-any.whl"
        _write_wheel(distribution / file_name, name, "1.0")
        packages[name] = {
            "file_name": file_name,
            "sha256": build_site.sha256_file(distribution / file_name),
            "depends": dependencies.get(name, []),
        }
    for name in build_site.CORE_FILES:
        (distribution / name).write_text(f"fake {name}", encoding="utf-8")
    (distribution / build_site.PYODIDE_LOCK_NAME).write_text(
        json.dumps({"info": {"python": "3.14.2"}, "packages": packages}), encoding="utf-8"
    )
    (distribution / "LICENSE").write_text("Licence of the runtime", encoding="utf-8")

    site = tmp_path / "site"
    (site / "js").mkdir(parents=True)
    (site / "index.html").write_text("<!doctype html>", encoding="utf-8")
    (site / "js" / "main.mjs").write_text("export {};", encoding="utf-8")
    (site / ".DS_Store").write_text("local", encoding="utf-8")
    base_url = distribution.as_uri() + "/"
    build_site.write_runtime_lock(
        site / build_site.RUNTIME_LOCK_NAME,
        cache_dir=tmp_path / "lock-cache",
        base_url=base_url,
        licence_urls={"LICENSE-runtime.txt": base_url + "LICENSE"},
    )
    subprocess.run(["git", "init", "--quiet"], cwd=site, check=True)
    subprocess.run(
        ["git", "add", "index.html", "js", build_site.RUNTIME_LOCK_NAME], cwd=site, check=True
    )
    wheel = tmp_path / _WHEEL_NAME
    _write_wheel(wheel, "dependence-forecastability", "9.8.7")
    return _Workspace(distribution, site, tmp_path / "cache", tmp_path / "out" / "site", wheel)


@pytest.mark.parametrize("name", ["pyodide.asm.wasm", "numpy-1.0-py3-none-any.whl"])
def test_hash_mismatch_fails(workspace: _Workspace, name: str) -> None:
    (workspace.distribution / name).write_bytes(b"tampered")

    with pytest.raises(build_site.SiteBuildError, match=f"Hash mismatch for {name}"):
        workspace.build()

    assert not workspace.output.exists()
    assert not (workspace.cache / name).exists()


def test_package_hash_must_agree_with_pyodide_lock(workspace: _Workspace) -> None:
    path = workspace.site / build_site.RUNTIME_LOCK_NAME
    lock = json.loads(path.read_text(encoding="utf-8"))
    numpy = next(item for item in lock["files"] if item["name"].startswith("numpy-"))
    numpy["sha256"] = "0" * 64
    path.write_text(json.dumps(lock), encoding="utf-8")

    with pytest.raises(build_site.SiteBuildError, match="pyodide-lock.json: numpy-1.0"):
        workspace.build()


def test_build_json_matches_wheel(workspace: _Workspace) -> None:
    returned = workspace.build()

    text = (workspace.output / "build.json").read_text(encoding="utf-8")
    info = json.loads(text)
    assert info == returned
    assert [path.name for path in (workspace.output / "wheels").iterdir()] == [info["wheel"]]
    published = workspace.output / "wheels" / info["wheel"]
    assert published.read_bytes() == workspace.wheel.read_bytes()
    assert info["wheel_sha256"] == build_site.sha256_file(workspace.wheel)
    assert info["package_version"] == "9.8.7"
    assert info["pyodide_version"] == build_site.PYODIDE_VERSION
    assert str(workspace.site.parent) not in text


def test_output_holds_only_the_listed_files(workspace: _Workspace) -> None:
    workspace.build()

    top_level = {path.name for path in workspace.output.iterdir()}
    assert top_level == {
        "index.html",
        "js",
        "pyodide",
        "wheels",
        "build.json",
        "runtime.lock.json",
        "THIRD_PARTY_LICENSES.txt",
    }
    runtime = {path.name for path in (workspace.output / "pyodide").iterdir()}
    assert "pydantic_core-1.0-py3-none-any.whl" in runtime
    assert "not_requested-1.0-py3-none-any.whl" not in runtime
    notice = (workspace.output / "THIRD_PARTY_LICENSES.txt").read_text(encoding="utf-8")
    for owner in ("the runtime", *build_site.PACKAGES, "pydantic-core"):
        assert f"Licence of {owner}" in notice


def test_offline_uses_only_a_valid_cache(workspace: _Workspace) -> None:
    with pytest.raises(build_site.SiteBuildError, match="--offline"):
        workspace.build(offline=True)

    workspace.build()
    for path in workspace.distribution.iterdir():
        path.unlink()
    workspace.build(offline=True)

    (workspace.cache / "pyodide.mjs").write_text("damaged", encoding="utf-8")
    with pytest.raises(build_site.SiteBuildError, match="pyodide.mjs is not in the cache"):
        workspace.build(offline=True)


@pytest.mark.parametrize("name", ["pyodide/pyodide.mjs", f"wheels/{_WHEEL_NAME}"])
def test_check_detects_a_changed_file(workspace: _Workspace, name: str) -> None:
    workspace.build()
    workspace.check()

    (workspace.output / name).write_bytes(b"changed")
    with pytest.raises(build_site.SiteBuildError, match="Hash mismatch"):
        workspace.check()


def test_untracked_file_is_not_copied(
    workspace: _Workspace, capsys: pytest.CaptureFixture[str]
) -> None:
    (workspace.site / "customer-repro.json").write_text("{}", encoding="utf-8")

    info = workspace.build(allow_untracked=True)

    assert not (workspace.output / "customer-repro.json").exists()
    assert set(info["site_files"]) == {"index.html", "js/main.mjs", "runtime.lock.json"}
    assert "customer-repro.json" in capsys.readouterr().err
    workspace.check()


def test_build_outside_git_needs_allow_untracked(workspace: _Workspace) -> None:
    shutil.rmtree(workspace.site / ".git")

    with pytest.raises(build_site.SiteBuildError, match="--allow-untracked"):
        workspace.build()

    info = workspace.build(allow_untracked=True)
    assert set(info["site_files"]) == {"index.html", "js/main.mjs", "runtime.lock.json"}
    workspace.check()


@pytest.mark.parametrize("name", ["extra.txt", "js/.hidden", "pyodide/extra.whl", "wheels/b.whl"])
def test_check_detects_an_extra_file(workspace: _Workspace, name: str) -> None:
    workspace.build()
    (workspace.output / name).write_text("stray", encoding="utf-8")

    with pytest.raises(build_site.SiteBuildError, match=f"unexpected .*{name}"):
        workspace.check()


def test_check_detects_an_edited_page_file(workspace: _Workspace) -> None:
    workspace.build()
    published = workspace.output / "js" / "main.mjs"
    original = published.read_bytes()

    published.write_text("edited", encoding="utf-8")
    with pytest.raises(build_site.SiteBuildError, match="Hash mismatch for js/main.mjs"):
        workspace.check()

    published.write_bytes(original)
    (workspace.site / "js" / "main.mjs").write_text("edited", encoding="utf-8")
    with pytest.raises(build_site.SiteBuildError, match="differs from its source file"):
        workspace.check()


def test_unrelated_output_folder_is_not_deleted(workspace: _Workspace) -> None:
    workspace.output.mkdir(parents=True)
    keep = workspace.output / "keep.txt"
    keep.write_text("mine", encoding="utf-8")

    with pytest.raises(build_site.SiteBuildError, match="not an earlier site build"):
        workspace.build()

    assert keep.read_text(encoding="utf-8") == "mine"


def test_committed_lock_lists_the_eight_packages() -> None:
    lock = build_site.load_runtime_lock(_REPO_ROOT / "site" / build_site.RUNTIME_LOCK_NAME)

    assert lock.packages == (
        "numpy",
        "scipy",
        "scikit-learn",
        "pandas",
        "pydantic",
        "joblib",
        "threadpoolctl",
        "pyyaml",
    )
    assert lock.pyodide_version == build_site.PYODIDE_VERSION
    assert {item.name for item in lock.files if item.kind == "core"} == set(build_site.CORE_FILES)
    assert all(item.url == lock.base_url + item.name for item in lock.files)


class _InlineCodeFinder(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: list[str] = []
        self._open_tag = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._open_tag = tag
        if tag == "style":
            self.found.append("<style>")
        for name, value in attrs:
            if name == "style" or name.startswith("on"):
                self.found.append(f"<{tag} {name}>")
            if (value or "").strip().lower().startswith("javascript:"):
                self.found.append(f"<{tag} {name}=javascript:>")

    def handle_endtag(self, tag: str) -> None:
        self._open_tag = ""

    def handle_data(self, data: str) -> None:
        if self._open_tag == "script" and data.strip():
            self.found.append("<script> body")


def _inline_code(html: str) -> list[str]:
    finder = _InlineCodeFinder()
    finder.feed(html)
    finder.close()
    return finder.found


@pytest.mark.parametrize(
    "html",
    [
        "<script>alert(1)</script>",
        '<p style="color:red">x</p>',
        '<button onclick="go()">x</button>',
        "<style>p{}</style>",
    ],
)
def test_inline_code_finder_detects(html: str) -> None:
    assert _inline_code(html)
    assert not _inline_code('<script type="module" src="js/main.mjs"></script><p>on</p>')


def test_site_has_no_inline_code() -> None:
    page = _REPO_ROOT / "site" / "index.html"
    if not page.is_file():
        pytest.skip("site/index.html does not exist yet")
    assert _inline_code(page.read_text(encoding="utf-8")) == []
