"""Pure tests for the updater's file mechanics — no Red, no network."""

import zipfile
from pathlib import Path

import pytest

from updater import core


def make_archive(path: Path, prefix: str = "CuffBotRed-abc1234", files: dict | None = None):
    """A GitHub-shaped archive: every member under one top-level prefix."""
    files = files if files is not None else {
        "enigmic/__init__.py": "async def setup(bot): ...\n",
        "enigmic/info.json": '{"requirements": ["pillow"]}',
        "updater/__init__.py": "async def setup(bot): ...\n",
        "updater/core.py": "X = 1\n",
        "README.md": "# repo readme, not managed\n",
    }
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{prefix}/", "")
        for name, content in files.items():
            archive.writestr(f"{prefix}/{name}", content)
    return path


def test_needs_update_matrix():
    assert core.needs_update(None, "abc") is True, "first run must converge on main"
    assert core.needs_update("abc", "abc") is False
    assert core.needs_update("abc", "def") is True
    assert core.needs_update("abc", "") is False, "an empty remote sha must never trigger"


def test_extract_pulls_only_managed_packages(tmp_path):
    archive = make_archive(tmp_path / "a.zip")
    results = core.extract_packages(archive, ["enigmic", "updater"], tmp_path / "staging")
    by_name = {r.package: r for r in results}
    assert set(by_name) == {"enigmic", "updater"}
    assert (tmp_path / "staging/enigmic/info.json").exists()
    assert (tmp_path / "staging/updater/core.py").read_text() == "X = 1\n"
    assert not (tmp_path / "staging/README.md").exists(), "unmanaged files must not escape the filter"


def test_missing_managed_package_refuses_the_update(tmp_path):
    # An archive without the package would otherwise silently delete a
    # running cog on swap.
    archive = make_archive(tmp_path / "a.zip", files={"enigmic/__init__.py": "pass\n"})
    with pytest.raises(core.UpdateError) as excinfo:
        core.extract_packages(archive, ["enigmic", "updater"], tmp_path / "staging")
    assert excinfo.value.stage == "extract"
    assert "updater" in excinfo.value.detail


@pytest.mark.parametrize(
    "member",
    ["prefix/../evil.py", "/abs/enigmic/x.py", "prefix/enigmic/../../evil.py"],
    ids=["top-traversal", "absolute", "nested-traversal"],
)
def test_hostile_archive_members_fail_loudly(tmp_path, member):
    path = tmp_path / "evil.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("prefix/enigmic/__init__.py", "pass\n")
        archive.writestr(member, "print('evil')\n")
    with pytest.raises(core.UpdateError) as excinfo:
        core.extract_packages(path, ["enigmic"], tmp_path / "staging")
    assert excinfo.value.stage == "inspect"


def test_symlink_entries_are_rejected(tmp_path):
    path = tmp_path / "link.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("prefix/enigmic/__init__.py", "pass\n")
        info = zipfile.ZipInfo("prefix/enigmic/link.py")
        info.external_attr = (0o120777 << 16)  # symlink mode bits
        archive.writestr(info, "target")
    with pytest.raises(core.UpdateError):
        core.extract_packages(path, ["enigmic"], tmp_path / "staging")


def test_compile_gate_catches_a_syntax_error(tmp_path):
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "good.py").write_text("x = 1\n")
    assert core.compile_gate(package) == []
    (package / "bad.py").write_text("def broken(:\n")
    errors = core.compile_gate(package)
    assert len(errors) == 1
    assert "bad.py" in errors[0]


def test_read_requirements(tmp_path):
    package = tmp_path / "pkg"
    package.mkdir()
    assert core.read_requirements(package) == [], "no info.json means no requirements"
    (package / "info.json").write_text('{"requirements": ["pillow", "numpy"]}')
    assert core.read_requirements(package) == ["pillow", "numpy"]
    (package / "info.json").write_text("not json at all")
    assert core.read_requirements(package) == [], "a broken info.json must not crash the update"


def test_swap_in_replaces_and_backs_up(tmp_path):
    staged = tmp_path / "staged"
    staged.mkdir()
    (staged / "new.py").write_text("new\n")
    target = tmp_path / "enigmic"
    target.mkdir()
    (target / "old.py").write_text("old\n")

    outcome = core.swap_in(staged, target)
    assert (target / "new.py").exists() and not (target / "old.py").exists()
    assert outcome.backup is not None and (outcome.backup / "old.py").exists()

    core.discard_backups(tmp_path, ["enigmic"])
    assert not outcome.backup.exists()


def test_swap_in_first_install_has_no_backup(tmp_path):
    staged = tmp_path / "staged"
    staged.mkdir()
    (staged / "new.py").write_text("new\n")
    outcome = core.swap_in(staged, tmp_path / "fresh")
    assert outcome.backup is None
    assert (tmp_path / "fresh/new.py").exists()


def test_failed_swap_restores_the_original(tmp_path, monkeypatch):
    staged = tmp_path / "staged"
    staged.mkdir()
    (staged / "new.py").write_text("new\n")
    target = tmp_path / "enigmic"
    target.mkdir()
    (target / "old.py").write_text("old\n")

    real_replace = Path.replace

    def failing_replace(self, other):
        if self == staged:
            raise OSError("disk said no")
        return real_replace(self, other)

    monkeypatch.setattr(Path, "replace", failing_replace)
    with pytest.raises(core.UpdateError) as excinfo:
        core.swap_in(staged, target)
    assert excinfo.value.stage == "swap"
    monkeypatch.undo()
    assert (target / "old.py").exists(), "the original package must be back in place"


def test_restore_backups_reverses_completed_swaps(tmp_path):
    # Two packages swapped, then the batch fails: both must come back.
    outcomes = []
    for name in ("alpha", "beta"):
        staged = tmp_path / f"staged-{name}"
        staged.mkdir()
        (staged / "new.py").write_text("new\n")
        target = tmp_path / name
        target.mkdir()
        (target / "old.py").write_text("old\n")
        outcomes.append(core.swap_in(staged, target))
    assert all((tmp_path / n / "new.py").exists() for n in ("alpha", "beta"))

    problems = core.restore_backups(tmp_path, outcomes)
    assert problems == []
    for name in ("alpha", "beta"):
        assert (tmp_path / name / "old.py").exists()
        assert not (tmp_path / name / "new.py").exists()


def test_plan_short_reads_like_the_updater_report():
    plan = core.UpdatePlan(old_sha=None, new_sha="deadbeefcafe", managed=["enigmic"])
    assert plan.short == "none → deadbee"
    plan = core.UpdatePlan(old_sha="0123456789ab", new_sha="deadbeefcafe", managed=[])
    assert plan.short == "0123456 → deadbee"
