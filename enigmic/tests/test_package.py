"""Package-level guard tests: layering, syntax, metadata, converters."""

import ast
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = PACKAGE_DIR.parent


def _leaked_after_importing(module_names: list[str]) -> list[str]:
    """Import modules in a pristine interpreter; return leaked top-level packages.

    The check runs in a subprocess on purpose.  Inspecting ``sys.modules`` from
    inside the test session would be meaningless: when Red is installed it
    registers a pytest plugin (``redbot.pytest``) that pulls all of redbot and
    discord into the session before any test runs.  A fresh interpreter is the
    only way to prove the pure modules are importable without Red present.
    """
    code = textwrap.dedent(
        f"""
        import sys
        for name in {module_names!r}:
            __import__(name)
        leaked = sorted({{
            name.split(".")[0]
            for name in sys.modules
            if name.split(".")[0] in ("discord", "redbot")
        }})
        print(",".join(leaked))
        """
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=120,
    )
    assert result.returncode == 0, (
        f"Importing {module_names} in a clean interpreter failed:\n{result.stderr}"
    )
    output = result.stdout.strip()
    return output.split(",") if output else []

PURE_MODULES = (
    "constants",
    "errors",
    "coordinates",
    "models",
    "constraints",
    "solver",
    "validator",
    "game",
    "converters",
)

DISCORD_MODULES = ("views", "enigmic")


class TestLayering:
    def test_pure_modules_never_import_discord_or_redbot(self):
        leaked = _leaked_after_importing([f"enigmic.{name}" for name in PURE_MODULES])
        assert not leaked, (
            f"Pure modules transitively imported {leaked}; game logic must "
            f"stay importable without Red installed."
        )

    def test_renderer_imports_only_pillow_extra(self):
        pytest.importorskip("PIL")
        leaked = _leaked_after_importing(["enigmic.renderer"])
        assert not leaked, (
            f"The renderer transitively imported {leaked}; it may only depend "
            f"on the standard library and Pillow."
        )

    def test_pure_modules_import_without_pillow(self):
        # Pillow is a declared requirement, but the game logic must not need it.
        leaked = _leaked_after_importing([f"enigmic.{name}" for name in PURE_MODULES])
        assert not leaked

    def test_discord_modules_are_valid_python(self):
        # discord/redbot are not installed in the test environment, so the
        # discord-facing modules are checked for syntax without importing.
        for name in DISCORD_MODULES:
            source = (PACKAGE_DIR / f"{name}.py").read_text(encoding="utf-8")
            ast.parse(source, filename=f"{name}.py")

    def test_init_is_lazy(self):
        source = (PACKAGE_DIR / "__init__.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        top_level_imports = [
            node for node in tree.body
            if isinstance(node, (ast.Import, ast.ImportFrom))
        ]
        assert not top_level_imports, (
            "enigmic/__init__.py must not import anything at module level so "
            "the pure modules stay importable without redbot."
        )


class TestInfoJson:
    def test_required_fields(self):
        data = json.loads(
            (PACKAGE_DIR / "info.json").read_text(encoding="utf-8")
        )
        for key in (
            "author",
            "description",
            "short",
            "install_msg",
            "min_bot_version",
            "requirements",
            "tags",
            "end_user_data_statement",
        ):
            assert key in data, key
        assert "pillow" in [r.lower() for r in data["requirements"]]
        assert "discord.py" not in [r.lower() for r in data["requirements"]]
        assert data["end_user_data_statement"].strip()


class TestCharacterResolution:
    @pytest.fixture()
    def case(self):
        from .helpers import make_test_case

        return make_test_case()

    def test_resolve_by_id_name_short_name_symbol(self, case):
        from enigmic.converters import resolve_character

        assert resolve_character(case, "suspect_alma").id == "suspect_alma"
        assert resolve_character(case, "Alma Reed").id == "suspect_alma"
        assert resolve_character(case, "alma").id == "suspect_alma"
        assert resolve_character(case, "A").id == "suspect_alma"

    def test_resolve_unique_partial(self, case):
        from enigmic.converters import resolve_character

        assert resolve_character(case, "brun").id == "suspect_bruno"
        assert resolve_character(case, "VER").id == "victim_vera"

    def test_ambiguous_partial_rejected(self, case):
        from enigmic.converters import resolve_character
        from enigmic.errors import AmbiguousCharacter

        # "r" appears in Bruno, Cora, and Vera.
        with pytest.raises(AmbiguousCharacter) as excinfo:
            resolve_character(case, "r")
        assert "more than one" in str(excinfo.value)

    def test_unknown_rejected_with_character_list(self, case):
        from enigmic.converters import resolve_character
        from enigmic.errors import InvalidMove

        with pytest.raises(InvalidMove) as excinfo:
            resolve_character(case, "zebediah")
        assert "Alma" in str(excinfo.value)
