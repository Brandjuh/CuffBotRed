"""Pure update mechanics for the CuffBotRed self-updater (S141).

Everything in this module is stdlib-only and side-effect-scoped so the
decision logic and the file mechanics are testable without Red, Discord, or a
network. The cog in ``updater.py`` is thin plumbing over these functions.

Design inherited from the CuffBot era (its S127 updater rebuild):

* **Count what must exist for the mechanism to work** — that count is its
  failure rate. This updater needs exactly one thing: the bot process can
  reach GitHub over HTTPS.
* **Gate before swap** — new code is staged and byte-compiled first; a syntax
  error keeps the old code running and is reported, instead of taking the cog
  down.
* **The swap must be reversible** — the previous package is renamed aside and
  restored if anything fails halfway.
"""

from __future__ import annotations

import json
import py_compile
import shutil
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

#: Staging directory created inside the cog base path, so renames stay on one
#: filesystem and ``Path.replace`` is atomic.
STAGING_DIRNAME = ".updater-staging"

#: Suffix for the safety copy of the package being replaced.
BACKUP_SUFFIX = ".updater-backup"


@dataclass
class ExtractResult:
    """What came out of an archive for one managed package."""

    package: str
    path: Path
    files: int


@dataclass
class UpdateError(Exception):
    """A failure that must keep the OLD code running."""

    stage: str
    detail: str

    def __str__(self) -> str:  # pragma: no cover - repr convenience
        return f"{self.stage}: {self.detail}"


@dataclass
class SwapOutcome:
    """One package swapped into place."""

    package: str
    target: Path
    backup: Path | None
    files: int = 0
    restored: bool = False


def needs_update(local_sha: str | None, remote_sha: str) -> bool:
    """Whether the remote commit differs from what is installed.

    ``local_sha`` is ``None`` on the very first run after installation: the
    files on disk came from a hand-delivered zip of *some* commit, so the
    honest first action is to converge on the branch head once rather than
    guessing that the zip matches it.
    """
    if not remote_sha:
        return False
    return local_sha != remote_sha


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def safe_members(
    archive: zipfile.ZipFile, managed: list[str]
) -> dict[str, list[zipfile.ZipInfo]]:
    """The archive members that belong to managed packages — and only those.

    GitHub archive zips prefix every member with ``<repo>-<ref>/``. That
    prefix is stripped for matching. Anything hostile is rejected rather than
    skipped silently: a zip that tries to escape the extraction root is not a
    malformed update, it is an attack, and the update must fail loudly.
    """
    members: dict[str, list[zipfile.ZipInfo]] = {name: [] for name in managed}
    for info in archive.infolist():
        raw = info.filename
        if raw.startswith("/") or "\\" in raw:
            raise UpdateError("inspect", f"unsafe member path: {raw!r}")
        parts = raw.split("/")
        if ".." in parts:
            raise UpdateError("inspect", f"path traversal in member: {raw!r}")
        # Symlinks do not survive zipfile extraction as links, but a link
        # entry means the archive is not the plain source tree we expect.
        if (info.external_attr >> 16) & 0o170000 == 0o120000:
            raise UpdateError("inspect", f"symlink in archive: {raw!r}")
        if len(parts) < 2:
            continue  # the bare top-level prefix directory entry
        package = parts[1]
        if package in members and len(parts) > 2 and not raw.endswith("/"):
            members[package].append(info)
    return members


def extract_packages(
    zip_path: Path, managed: list[str], staging: Path
) -> list[ExtractResult]:
    """Extract each managed package from a GitHub archive into ``staging``.

    Returns one result per package that actually appeared in the archive.
    A managed package MISSING from the archive raises: an update that would
    silently delete a running cog is never what anyone wants.
    """
    staging.mkdir(parents=True, exist_ok=True)
    results: list[ExtractResult] = []
    with zipfile.ZipFile(zip_path) as archive:
        members = safe_members(archive, managed)
        for package in managed:
            infos = members.get(package, [])
            if not infos:
                raise UpdateError("extract", f"package {package!r} is not in the archive")
            dest_root = staging / package
            if dest_root.exists():
                shutil.rmtree(dest_root)
            count = 0
            for info in infos:
                relative = Path(*info.filename.split("/")[2:])
                target = (dest_root / relative).resolve()
                if not _is_within(target, staging.resolve()):
                    raise UpdateError("extract", f"member escapes staging: {info.filename!r}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out)
                count += 1
            results.append(ExtractResult(package=package, path=dest_root, files=count))
    return results


def compile_gate(package_dir: Path) -> list[str]:
    """Byte-compile every ``.py`` file; return human-readable failures.

    The CuffBot updater gated restarts on its test suite; a live bot cannot
    run pytest mid-flight, but it can refuse to swap in code that does not
    even parse — which is the failure mode that actually takes a cog down.
    """
    errors: list[str] = []
    for path in sorted(package_dir.rglob("*.py")):
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as error:
            errors.append(str(error.exc_value or error))
    return errors


def read_requirements(package_dir: Path) -> list[str]:
    """The pip requirements a package's ``info.json`` declares, if any."""
    info_path = package_dir / "info.json"
    if not info_path.exists():
        return []
    try:
        data = json.loads(info_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    requirements = data.get("requirements", [])
    return [str(item) for item in requirements] if isinstance(requirements, list) else []


def swap_in(staged: Path, target: Path) -> SwapOutcome:
    """Replace ``target`` with ``staged``, keeping a restorable backup.

    Both paths must live on the same filesystem (they do: staging is created
    inside the cog base path), so each step is a single atomic rename.
    """
    backup = target.with_name(target.name + BACKUP_SUFFIX)
    if backup.exists():
        shutil.rmtree(backup)
    had_target = target.exists()
    outcome = SwapOutcome(package=target.name, target=target, backup=backup if had_target else None)
    if had_target:
        target.replace(backup)
    try:
        staged.replace(target)
    except OSError as error:
        if had_target:
            backup.replace(target)
            outcome.restored = True
        raise UpdateError("swap", f"could not move {staged} into place: {error}") from error
    outcome.files = sum(1 for _ in target.rglob("*") if _.is_file())
    return outcome


def discard_backups(base: Path, managed: list[str]) -> None:
    """Remove the safety copies once every package swapped cleanly."""
    for package in managed:
        backup = base / (package + BACKUP_SUFFIX)
        if backup.exists():
            shutil.rmtree(backup, ignore_errors=True)


def restore_backups(base: Path, swapped: list[SwapOutcome]) -> list[str]:
    """Undo completed swaps after a later one failed. Returns restore errors."""
    problems: list[str] = []
    for outcome in reversed(swapped):
        if outcome.backup is None or not outcome.backup.exists():
            continue
        try:
            if outcome.target.exists():
                shutil.rmtree(outcome.target)
            outcome.backup.replace(outcome.target)
        except OSError as error:  # pragma: no cover - fs failure of last resort
            problems.append(f"{outcome.package}: {error}")
    return problems


@dataclass
class UpdatePlan:
    """Everything decided about one update, before anything is touched."""

    old_sha: str | None
    new_sha: str
    managed: list[str]
    staged: list[ExtractResult] = field(default_factory=list)

    @property
    def short(self) -> str:
        old = (self.old_sha or "none")[:7]
        return f"{old} → {self.new_sha[:7]}"
