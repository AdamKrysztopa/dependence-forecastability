"""Assemble the deployable browser page with a pinned, verified Pyodide runtime.

The output folder holds the git-tracked files of ``site/``, the pinned runtime under
``pyodide/``, the project wheel under ``wheels/``, ``build.json``, and the licences of everything
redistributed.

Usage::

    uv run python scripts/build_site.py                  # build outputs/site/
    uv run python scripts/build_site.py --wheel X.whl    # use an existing wheel
    uv run python scripts/build_site.py --offline        # use the cache only
    uv run python scripts/build_site.py --check          # verify an existing build
    uv run python scripts/build_site.py --lock           # regenerate site/runtime.lock.json

Exit codes: 0 on success, 1 on a failed build or check, 2 on wrong arguments.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
import zipfile
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from email.parser import Parser
from pathlib import Path
from typing import Any, Literal

REPO_ROOT = Path(__file__).resolve().parents[1]

PYODIDE_VERSION = "314.0.8"
PACKAGES = (
    "numpy",
    "scipy",
    "scikit-learn",
    "pandas",
    "pydantic",
    "joblib",
    "threadpoolctl",
    "pyyaml",
)
PYODIDE_LOCK_NAME = "pyodide-lock.json"
CORE_FILES = (
    "pyodide.mjs",
    "pyodide.asm.mjs",
    "pyodide.asm.wasm",
    "python_stdlib.zip",
    PYODIDE_LOCK_NAME,
)
RUNTIME_LOCK_NAME = "runtime.lock.json"
BUILD_INFO_NAME = "build.json"
NOTICE_NAME = "THIRD_PARTY_LICENSES.txt"
WHEEL_DISTRIBUTION = "dependence-forecastability"

_GENERATED_NAMES = frozenset({"pyodide", "wheels", BUILD_INFO_NAME, NOTICE_NAME})
_PUBLISHABLE_SUFFIXES = frozenset(
    {".html", ".css", ".mjs", ".js", ".json", ".txt", ".svg", ".png", ".ico", ".woff2"}
)
_SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*")
_LICENCE_NAME = re.compile(r"(LICEN[CS]E|COPYING|NOTICE)([._-].*)?", re.IGNORECASE)
_CHUNK_BYTES = 1 << 20
_DOWNLOAD_ATTEMPTS = 3
_TIMEOUT_SECONDS = 60

FileKind = Literal["core", "package", "licence"]


class SiteBuildError(RuntimeError):
    """A build or check that must not produce a deployable site."""


@dataclass(frozen=True)
class PinnedFile:
    """One file to fetch, with the content it must have."""

    name: str
    kind: FileKind
    url: str
    sha256: str
    size: int

    def __post_init__(self) -> None:
        if not _SAFE_NAME.fullmatch(self.name):
            raise SiteBuildError(f"Unsafe file name in the runtime lock: {self.name!r}")


@dataclass(frozen=True)
class RuntimeLock:
    """The pinned runtime described by ``site/runtime.lock.json``."""

    pyodide_version: str
    python_version: str
    base_url: str
    packages: tuple[str, ...]
    total_bytes: int
    files: tuple[PinnedFile, ...]
    licence_files: tuple[PinnedFile, ...]

    def file(self, name: str) -> PinnedFile:
        """Return the pinned runtime file called ``name``."""
        for item in self.files:
            if item.name == name:
                return item
        raise SiteBuildError(f"{RUNTIME_LOCK_NAME} does not list {name}")


def sha256_file(path: Path) -> str:
    """Return the SHA-256 of a file as lowercase hex."""
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SiteBuildError(f"Cannot read {path.name}: {error}") from error
    if not isinstance(data, dict):
        raise SiteBuildError(f"{path.name} is not a JSON object")
    return data


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def load_runtime_lock(path: Path) -> RuntimeLock:
    """Read and validate ``runtime.lock.json``.

    Args:
        path: Location of the lock file.

    Returns:
        The parsed lock.

    Raises:
        SiteBuildError: If the file is missing, malformed, or inconsistent.
    """
    data = _read_json(path)
    try:
        lock = RuntimeLock(
            pyodide_version=data["pyodide_version"],
            python_version=data["python_version"],
            base_url=data["base_url"],
            packages=tuple(data["packages"]),
            total_bytes=data["total_bytes"],
            files=tuple(PinnedFile(**item) for item in data["files"]),
            licence_files=tuple(PinnedFile(**item) for item in data["licence_files"]),
        )
    except (KeyError, TypeError) as error:
        raise SiteBuildError(f"{path.name} is malformed: {error!r}") from error
    names = [item.name for item in (*lock.files, *lock.licence_files)]
    if len(names) != len(set(names)):
        raise SiteBuildError(f"{path.name} lists a file twice")
    if sum(item.size for item in lock.files) != lock.total_bytes:
        raise SiteBuildError(f"{path.name}: total_bytes does not match the listed files")
    return lock


def _normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def resolve_packages(pyodide_lock: dict[str, Any], packages: tuple[str, ...]) -> dict[str, str]:
    """Resolve packages and their dependencies from ``pyodide-lock.json``.

    Args:
        pyodide_lock: Parsed ``pyodide-lock.json``.
        packages: Top-level package names.

    Returns:
        File name to SHA-256, sorted by file name.

    Raises:
        SiteBuildError: If a package is not part of the distribution.
    """
    entries = {_normalize(name): entry for name, entry in pyodide_lock["packages"].items()}
    pending = [_normalize(name) for name in packages]
    seen: set[str] = set()
    files: dict[str, str] = {}
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        if name not in entries:
            raise SiteBuildError(f"{PYODIDE_LOCK_NAME} has no package {name!r}")
        entry = entries[name]
        files[entry["file_name"]] = entry["sha256"]
        pending.extend(_normalize(dependency) for dependency in entry["depends"])
    return dict(sorted(files.items()))


def _download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")
    for attempt in range(1, _DOWNLOAD_ATTEMPTS + 1):
        try:
            with (
                urllib.request.urlopen(url, timeout=_TIMEOUT_SECONDS) as response,
                partial.open("wb") as handle,
            ):
                shutil.copyfileobj(response, handle, _CHUNK_BYTES)
            partial.replace(destination)
            return
        except OSError as error:
            partial.unlink(missing_ok=True)
            permanent = isinstance(error, urllib.error.HTTPError) and error.code < 500
            if permanent or attempt == _DOWNLOAD_ATTEMPTS:
                raise SiteBuildError(f"Cannot download {url}: {error}") from error
            time.sleep(2**attempt)


def _verify(path: Path, item: PinnedFile) -> None:
    actual = sha256_file(path)
    if actual != item.sha256:
        raise SiteBuildError(
            f"Hash mismatch for {item.name}: expected {item.sha256}, got {actual} ({item.url})"
        )
    if path.stat().st_size != item.size:
        raise SiteBuildError(f"Size mismatch for {item.name}: expected {item.size} bytes")


def fetch_pinned(item: PinnedFile, cache_dir: Path, *, offline: bool) -> Path:
    """Return a verified cached copy of a pinned file, downloading it if needed.

    Args:
        item: The file to fetch.
        cache_dir: Folder with the cached downloads.
        offline: Fail instead of downloading.

    Returns:
        Path to the verified file.

    Raises:
        SiteBuildError: If the file is unavailable or its content is wrong.
    """
    path = cache_dir / item.name
    if path.is_file() and sha256_file(path) == item.sha256:
        return path
    if offline:
        raise SiteBuildError(f"{item.name} is not in the cache, or is damaged; --offline is set")
    print(f"downloading {item.name} ({item.size / 1e6:.1f} MB)")
    _download(item.url, path)
    try:
        _verify(path, item)
    except SiteBuildError:
        path.unlink()
        raise
    return path


def _check_against_pyodide_lock(lock: RuntimeLock, pyodide_lock_path: Path) -> None:
    pyodide_lock = _read_json(pyodide_lock_path)
    expected = resolve_packages(pyodide_lock, lock.packages)
    pinned = {item.name: item.sha256 for item in lock.files if item.kind == "package"}
    wrong = sorted(
        name for name in expected.keys() | pinned.keys() if expected.get(name) != pinned.get(name)
    )
    if wrong:
        raise SiteBuildError(
            f"Hash mismatch between {RUNTIME_LOCK_NAME} and {PYODIDE_LOCK_NAME}: {', '.join(wrong)}"
        )


def fetch_runtime(lock: RuntimeLock, cache_dir: Path, *, offline: bool) -> dict[str, Path]:
    """Fetch every pinned file and verify it against both lock files.

    Args:
        lock: The runtime lock.
        cache_dir: Folder with the cached downloads.
        offline: Fail instead of downloading.

    Returns:
        File name to verified path.
    """
    lock_path = fetch_pinned(lock.file(PYODIDE_LOCK_NAME), cache_dir, offline=offline)
    _check_against_pyodide_lock(lock, lock_path)
    return {
        item.name: fetch_pinned(item, cache_dir, offline=offline)
        for item in (*lock.files, *lock.licence_files)
    }


def write_runtime_lock(
    path: Path,
    *,
    cache_dir: Path,
    base_url: str | None = None,
    licence_urls: dict[str, str] | None = None,
) -> RuntimeLock:
    """Regenerate ``runtime.lock.json`` from the distribution.

    Core files are always downloaded again, because their recorded hashes come from this download.

    Args:
        path: Where to write the lock.
        cache_dir: Folder for the downloads.
        base_url: Distribution folder; defaults to the official one.
        licence_urls: File name to URL for licences that the distribution does not contain.

    Returns:
        The lock that was written.
    """
    base = base_url or f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE_VERSION}/full/"

    def pin(name: str, kind: FileKind, url: str, expected: str | None = None) -> PinnedFile:
        target = cache_dir / name
        if expected is None or not target.is_file() or sha256_file(target) != expected:
            print(f"downloading {name}")
            _download(url, target)
        item = PinnedFile(
            name=name,
            kind=kind,
            url=url,
            sha256=expected or sha256_file(target),
            size=target.stat().st_size,
        )
        _verify(target, item)
        return item

    core = [pin(name, "core", base + name) for name in CORE_FILES]
    pyodide_lock = _read_json(cache_dir / PYODIDE_LOCK_NAME)
    python_version = pyodide_lock["info"]["python"]
    if licence_urls is None:
        raw = "https://raw.githubusercontent.com"
        licence_urls = {
            "LICENSE-pyodide.txt": f"{raw}/pyodide/pyodide/{PYODIDE_VERSION}/LICENSE",
            "LICENSE-cpython.txt": f"{raw}/python/cpython/v{python_version}/LICENSE",
        }
    wheels = [
        pin(name, "package", base + name, digest)
        for name, digest in resolve_packages(pyodide_lock, PACKAGES).items()
    ]
    files = (*core, *wheels)
    lock = RuntimeLock(
        pyodide_version=PYODIDE_VERSION,
        python_version=python_version,
        base_url=base,
        packages=PACKAGES,
        total_bytes=sum(item.size for item in files),
        files=files,
        licence_files=tuple(pin(name, "licence", url) for name, url in licence_urls.items()),
    )
    _write_json(path, asdict(lock))
    return lock


def read_wheel_version(wheel: Path) -> str:
    """Return the version in a project wheel after checking that it is this project's wheel.

    Args:
        wheel: Path to the wheel.

    Returns:
        The version from the wheel metadata.

    Raises:
        SiteBuildError: If the file is not a pure-Python wheel of this project.
    """
    try:
        with zipfile.ZipFile(wheel) as archive:
            names = [n for n in archive.namelist() if n.endswith(".dist-info/METADATA")]
            if len(names) != 1:
                raise SiteBuildError(f"{wheel.name} has no single METADATA file")
            metadata = Parser().parsestr(archive.read(names[0]).decode("utf-8"), headersonly=True)
    except (OSError, zipfile.BadZipFile) as error:
        raise SiteBuildError(f"Cannot read wheel {wheel.name}: {error}") from error
    version = metadata["Version"]
    expected_name = f"{WHEEL_DISTRIBUTION.replace('-', '_')}-{version}-py3-none-any.whl"
    if _normalize(metadata["Name"] or "") != WHEEL_DISTRIBUTION or wheel.name != expected_name:
        raise SiteBuildError(f"{wheel.name} is not a {WHEEL_DISTRIBUTION} wheel")
    return version


def build_wheel(repo_root: Path, out_dir: Path) -> Path:
    """Build the project wheel with uv, leaving nothing in the uv cache.

    Args:
        repo_root: Project folder.
        out_dir: Folder that receives the wheel.

    Returns:
        Path to the wheel.
    """
    command = ["uv", "build", "--wheel", "--no-cache", "--quiet", "--out-dir", str(out_dir)]
    try:
        subprocess.run(command, cwd=repo_root, check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        raise SiteBuildError(f"uv build failed: {error}") from error
    wheels = list(out_dir.glob("*.whl"))
    if len(wheels) != 1:
        raise SiteBuildError(f"uv build produced {len(wheels)} wheels, expected 1")
    return wheels[0]


def _git(repo_root: Path, *arguments: str) -> str:
    try:
        result = subprocess.run(
            ["git", *arguments], cwd=repo_root, check=True, capture_output=True, text=True
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise SiteBuildError(f"git {arguments[0]} failed: {error}") from error
    return result.stdout.strip()


def _in_git_checkout(folder: Path) -> bool:
    try:
        return _git(folder, "rev-parse", "--is-inside-work-tree") == "true"
    except SiteBuildError:
        return False


def _require_checkout(folder: Path, *, allow_untracked: bool) -> bool:
    """Return whether ``folder`` is in a git checkout; raise if it must be and is not."""
    if _in_git_checkout(folder):
        return True
    if allow_untracked:
        return False
    raise SiteBuildError(
        f"{folder} is not in a usable git checkout, so tracked page files cannot be told from "
        "stray ones; pass --allow-untracked to publish every visible file in it"
    )


def _git_files(folder: Path, *options: str) -> set[str]:
    return {name for name in _git(folder, "ls-files", "-z", *options).split("\0") if name}


def list_site_sources(
    site_dir: Path, *, allow_untracked: bool = False
) -> tuple[list[str], list[str]]:
    """List the page files to publish.

    Args:
        site_dir: Folder with the page sources.
        allow_untracked: Outside a git checkout, accept every visible file. Inside a checkout
            this has no effect: only tracked files are published.

    Returns:
        The files to publish and the untracked files left out, relative to ``site_dir``.

    Raises:
        SiteBuildError: If there is no git checkout and ``allow_untracked`` is false, or if git
            tracks nothing in ``site_dir``.
    """
    if _require_checkout(site_dir, allow_untracked=allow_untracked):
        tracked = _git_files(site_dir)
        if not tracked:
            raise SiteBuildError(f"git tracks no files in {site_dir}")
        return sorted(tracked), sorted(_git_files(site_dir, "--others"))
    visible = [
        path.relative_to(site_dir)
        for path in site_dir.rglob("*")
        if path.is_symlink() or not path.is_dir()
    ]
    return sorted(
        path.as_posix() for path in visible if not any(part.startswith(".") for part in path.parts)
    ), []


def _copy_site_sources(site_dir: Path, staging: Path, names: list[str]) -> dict[str, str]:
    """Copy the named page files and return their SHA-256 by relative path."""
    manifest: dict[str, str] = {}
    for name in names:
        source = site_dir / name
        if source.is_symlink():
            raise SiteBuildError(f"site/{name} is a symbolic link")
        if name.split("/", 1)[0] in _GENERATED_NAMES:
            raise SiteBuildError(f"site/{name} collides with a generated name")
        if not source.is_file():
            raise SiteBuildError(f"site/{name} is tracked by git but is not a file on disk")
        if source.suffix not in _PUBLISHABLE_SUFFIXES:
            raise SiteBuildError(f"site/{name} has an unexpected file type")
        target = staging / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        manifest[name] = sha256_file(target)
    return manifest


def _wheel_licences(wheel: Path) -> list[tuple[str, str]]:
    licences: dict[str, str] = {}
    with zipfile.ZipFile(wheel) as archive:
        # Shortest path first, so that a repeated text is listed under its main name.
        for member in sorted(archive.namelist(), key=lambda name: (name.count("/"), name)):
            base = member.rsplit("/", 1)[-1]
            if _LICENCE_NAME.fullmatch(base) and not base.endswith(".py"):
                text = archive.read(member).decode("utf-8", errors="replace").strip()
                licences.setdefault(text, member)
    if not licences:
        raise SiteBuildError(f"{wheel.name} contains no licence file")
    return [(member, text) for text, member in licences.items()]


def render_notice(lock: RuntimeLock, runtime: dict[str, Path]) -> str:
    """Render the third-party licence notice from the texts of the pinned files.

    Args:
        lock: The runtime lock.
        runtime: File name to verified path.

    Returns:
        The notice as plain text.
    """
    rule = "=" * 80
    parts = [
        "Third-party licences\n\n"
        f"This site redistributes unmodified files from Pyodide {lock.pyodide_version}\n"
        f"(including CPython {lock.python_version}) and the Python packages listed below.\n"
        f"Files: {lock.base_url}\n"
        f"Pyodide source: https://github.com/pyodide/pyodide/tree/{lock.pyodide_version}\n"
    ]
    for item in lock.licence_files:
        text = runtime[item.name].read_text(encoding="utf-8").strip()
        parts.append(f"{rule}\n{item.name}\n{rule}\n\n{text}\n")
    for item in lock.files:
        if item.kind != "package":
            continue
        for member, text in _wheel_licences(runtime[item.name]):
            parts.append(f"{rule}\n{item.name}: {member}\n{rule}\n\n{text}\n")
    return "\n".join(parts)


def _replace_output(staging: Path, output_dir: Path) -> None:
    if output_dir.exists():
        if any(output_dir.iterdir()) and not (output_dir / BUILD_INFO_NAME).is_file():
            raise SiteBuildError(f"{output_dir} is not empty and is not an earlier site build")
        shutil.rmtree(output_dir)
    staging.rename(output_dir)


def assemble_site(
    *,
    site_dir: Path,
    output_dir: Path,
    cache_dir: Path,
    wheel: Path,
    commit: str,
    dirty: bool,
    offline: bool,
    allow_untracked: bool = False,
) -> dict[str, Any]:
    """Assemble the deployable folder and replace the previous one.

    Args:
        site_dir: Committed page sources with ``runtime.lock.json``.
        output_dir: Folder to create.
        cache_dir: Folder with the cached downloads.
        wheel: Project wheel to publish with the page.
        commit: Commit SHA recorded in ``build.json``.
        dirty: Whether the working tree had uncommitted changes.
        offline: Fail instead of downloading.
        allow_untracked: Outside a git checkout, publish every visible page file.

    Returns:
        The content of ``build.json``.

    Raises:
        SiteBuildError: If any input is missing or does not match its hash.
    """
    site_dir, output_dir, cache_dir = (p.resolve() for p in (site_dir, output_dir, cache_dir))
    for folder in (output_dir, cache_dir):
        if folder.is_relative_to(site_dir) or site_dir.is_relative_to(folder):
            raise SiteBuildError(f"{folder} must not overlap with {site_dir}")
    if output_dir.is_relative_to(cache_dir) or cache_dir.is_relative_to(output_dir):
        raise SiteBuildError("The cache folder and the output folder must not overlap")

    lock = load_runtime_lock(site_dir / RUNTIME_LOCK_NAME)
    names, skipped = list_site_sources(site_dir, allow_untracked=allow_untracked)
    if skipped:
        print(f"skipped untracked files in {site_dir}: {', '.join(skipped)}", file=sys.stderr)
    version = read_wheel_version(wheel)
    runtime = fetch_runtime(lock, cache_dir, offline=offline)

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output_dir.parent, prefix=".site-") as temporary:
        # A subfolder, because the temporary directory itself is private (mode 0700).
        staging = Path(temporary) / "site"
        (staging / "pyodide").mkdir(parents=True)
        (staging / "wheels").mkdir()
        site_files = _copy_site_sources(site_dir, staging, names)
        for item in lock.files:
            shutil.copyfile(runtime[item.name], staging / "pyodide" / item.name)
        published_wheel = staging / "wheels" / wheel.name
        shutil.copyfile(wheel, published_wheel)
        (staging / NOTICE_NAME).write_text(render_notice(lock, runtime), encoding="utf-8")
        info: dict[str, Any] = {
            "commit": commit,
            "dirty": dirty,
            "package_version": version,
            "wheel": wheel.name,
            "wheel_sha256": sha256_file(published_wheel),
            "pyodide_version": lock.pyodide_version,
            "built_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "site_files": site_files,
        }
        _write_json(staging / BUILD_INFO_NAME, info)
        check_site(staging, site_dir / RUNTIME_LOCK_NAME)
        _replace_output(staging, output_dir)
    return info


def check_site(output_dir: Path, lock_path: Path) -> None:
    """Verify an assembled site against the lock and its own ``build.json``.

    Args:
        output_dir: The assembled folder.
        lock_path: The committed ``runtime.lock.json``.

    Raises:
        SiteBuildError: If a file is missing, unexpected, or has the wrong content.
    """
    lock = load_runtime_lock(lock_path)
    info = _read_json(output_dir / BUILD_INFO_NAME)
    site_files = info.get("site_files")
    if not isinstance(site_files, dict) or RUNTIME_LOCK_NAME not in site_files:
        raise SiteBuildError(f"{BUILD_INFO_NAME} has no usable site_files list; build again")

    wheel_name = f"wheels/{info.get('wheel')}"
    expected = {f"pyodide/{item.name}" for item in lock.files}
    expected |= {*site_files, wheel_name, BUILD_INFO_NAME, NOTICE_NAME}
    entries = [path for path in output_dir.rglob("*") if path.is_symlink() or not path.is_dir()]
    present = {path.relative_to(output_dir).as_posix() for path in entries}
    if present != expected:
        raise SiteBuildError(
            f"The site does not hold exactly the expected files: missing "
            f"{sorted(expected - present)}, unexpected {sorted(present - expected)}"
        )
    links = sorted(path.name for path in entries if path.is_symlink())
    if links:
        raise SiteBuildError(f"The site contains symbolic links: {links}")

    site_dir = lock_path.parent
    if _in_git_checkout(site_dir):
        changed = sorted(site_files.keys() ^ _git_files(site_dir))
        if changed:
            raise SiteBuildError(f"Published page files differ from those git tracks: {changed}")
    for name, digest in site_files.items():
        if sha256_file(output_dir / name) != digest:
            raise SiteBuildError(f"Hash mismatch for {name} against {BUILD_INFO_NAME}")
        source = site_dir / name
        if not source.is_file() or sha256_file(source) != digest:
            raise SiteBuildError(f"{name} in the site differs from its source file; build again")

    for item in lock.files:
        _verify(output_dir / "pyodide" / item.name, item)
    _check_against_pyodide_lock(lock, output_dir / "pyodide" / PYODIDE_LOCK_NAME)

    wheel = output_dir / wheel_name
    if sha256_file(wheel) != info.get("wheel_sha256"):
        raise SiteBuildError(f"Hash mismatch for {wheel.name} against {BUILD_INFO_NAME}")
    if read_wheel_version(wheel) != info.get("package_version"):
        raise SiteBuildError(f"{BUILD_INFO_NAME}: package_version differs from the wheel")
    if info.get("pyodide_version") != lock.pyodide_version:
        raise SiteBuildError(f"{BUILD_INFO_NAME}: pyodide_version differs from the lock")


def _build(arguments: argparse.Namespace) -> None:
    started = time.monotonic()
    commit, dirty = "unknown", True
    if _require_checkout(REPO_ROOT, allow_untracked=arguments.allow_untracked):
        commit = _git(REPO_ROOT, "rev-parse", "HEAD")
        dirty = bool(_git(REPO_ROOT, "status", "--porcelain"))
    with tempfile.TemporaryDirectory(prefix="site-wheel-") as temporary:
        wheel = arguments.wheel or build_wheel(REPO_ROOT, Path(temporary))
        project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        expected = project["project"]["version"]
        if (version := read_wheel_version(wheel)) != expected:
            raise SiteBuildError(f"The wheel has version {version}, pyproject.toml has {expected}")
        info = assemble_site(
            site_dir=arguments.site_dir,
            output_dir=arguments.output,
            cache_dir=arguments.cache_dir,
            wheel=wheel,
            commit=commit,
            dirty=dirty,
            offline=arguments.offline,
            allow_untracked=arguments.allow_untracked,
        )
    files = [path for path in arguments.output.rglob("*") if path.is_file()]
    size = sum(path.stat().st_size for path in files)
    if dirty:
        print("warning: the working tree has uncommitted changes", file=sys.stderr)
    print(
        f"built {arguments.output}: {len(files)} files, {size / 1e6:.1f} MB, "
        f"{info['wheel']}, {time.monotonic() - started:.1f} s"
    )


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Assemble the deployable browser page.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--lock", action="store_true", help=f"regenerate site/{RUNTIME_LOCK_NAME}")
    mode.add_argument("--check", action="store_true", help="verify an existing build")
    parser.add_argument("--offline", action="store_true", help="fail instead of downloading")
    parser.add_argument("--wheel", type=Path, help="use this wheel instead of building one")
    parser.add_argument(
        "--allow-untracked",
        action="store_true",
        help="outside a git checkout, publish every visible file in site/",
    )
    parser.add_argument("--site-dir", type=Path, default=REPO_ROOT / "site")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "outputs" / "site")
    parser.add_argument("--cache-dir", type=Path, default=REPO_ROOT / "outputs" / "pyodide-cache")
    arguments = parser.parse_args(argv)
    if arguments.lock and arguments.offline:
        parser.error("--lock needs the network; do not combine it with --offline")
    if arguments.wheel and (arguments.lock or arguments.check):
        parser.error("--wheel applies only to a build")
    return arguments


def main(argv: list[str] | None = None) -> int:
    """Run the command line interface.

    Args:
        argv: Arguments without the program name; defaults to ``sys.argv``.

    Returns:
        The process exit code.
    """
    arguments = _parse_args(argv)
    lock_path = arguments.site_dir / RUNTIME_LOCK_NAME
    try:
        if arguments.lock:
            arguments.site_dir.mkdir(parents=True, exist_ok=True)
            lock = write_runtime_lock(lock_path, cache_dir=arguments.cache_dir)
            print(f"wrote {lock_path}: {len(lock.files)} files, {lock.total_bytes} bytes")
        elif arguments.check:
            check_site(arguments.output, lock_path)
            print(f"{arguments.output} matches {RUNTIME_LOCK_NAME} and {BUILD_INFO_NAME}")
        else:
            _build(arguments)
    except SiteBuildError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
