"""Integration tests for the Updater cog — the with-Red tier.

The seams (`fetch_sha`, `fetch_zip`, `pip_install`) are injected, so a full
update runs end to end against a temp directory with no network and no pip.
Follows the enigmic integration-test conventions: skipped without Red, a real
``Config`` on a temporary data path, and each test's async work inside ONE
``asyncio.run`` so loop-bound primitives never cross event loops.
"""

from __future__ import annotations

import asyncio
import io
import zipfile

import pytest

discord = pytest.importorskip("discord", reason="the Discord layer needs discord.py")
pytest.importorskip("redbot", reason="the Discord layer needs Red")

from updater import core  # noqa: E402

SHA_A = "a" * 40
SHA_B = "b" * 40


class FakeCogMgr:
    def __init__(self, specs):
        self.specs = specs

    async def find_cog(self, name):
        return self.specs.get(name)


class FakeBot:
    """Just enough Red bot for the updater: extensions + reload machinery."""

    def __init__(self, loaded):
        self.extensions = {name: object() for name in loaded}
        self.unloaded, self.loaded_specs, self.loaded_packages = [], [], []
        self._cog_mgr = FakeCogMgr({name: f"spec:{name}" for name in loaded})

    async def unload_extension(self, name):
        self.unloaded.append(name)
        self.extensions.pop(name, None)

    async def load_extension(self, spec):
        self.loaded_specs.append(spec)
        self.extensions[str(spec).split(":", 1)[1]] = object()

    async def add_loaded_package(self, name):
        self.loaded_packages.append(name)

    def get_channel(self, channel_id):
        return None


def github_zip(files, sha=SHA_A):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(f"CuffBotRed-{sha}/{name}", content)
    return buffer.getvalue()


GOOD_ZIP_FILES = {
    "enigmic/__init__.py": "NEW = True\n",
    "enigmic/info.json": '{"requirements": ["pillow"]}',
    "updater/__init__.py": "async def setup(bot): ...\n",
}


@pytest.fixture()
def env(tmp_path):
    """Temp data path for a real Config, plus a cogs dir with a live package."""
    from redbot.core import data_manager

    original = getattr(data_manager, "basic_config", None)
    data_manager.basic_config = dict(data_manager.basic_config_default)
    data_manager.basic_config["DATA_PATH"] = str(tmp_path / "data")

    from redbot.core import config as config_module

    config_module._config_cache = {}

    base = tmp_path / "cogs"
    (base / "enigmic").mkdir(parents=True)
    (base / "enigmic" / "__init__.py").write_text("OLD = True\n")

    state = {"sha": SHA_A, "zip": github_zip(GOOD_ZIP_FILES), "pip": [], "announced": []}
    try:
        yield base, state
    finally:
        if original is not None:
            data_manager.basic_config = original


def make_updater(base, state, loaded=("enigmic",)):
    """Build the cog INSIDE the running loop with every seam injected."""
    from updater.updater import Updater

    async def fetch_sha(repo, branch):
        return state["sha"]

    async def fetch_zip(repo, sha):
        return state["zip"]

    async def pip_install(requirement):
        state["pip"].append(requirement)
        return True, ""

    bot = FakeBot(loaded=list(loaded))
    updater = Updater(
        bot, fetch_sha=fetch_sha, fetch_zip=fetch_zip, pip_install=pip_install, base_path=base
    )

    async def announce(message):
        state["announced"].append(message)

    updater._announce = announce
    return updater, bot


def test_full_update_swaps_reloads_and_records(env):
    base, state = env

    async def scenario():
        updater, bot = make_updater(base, state)
        await updater.config.managed.set(["enigmic", "updater"])
        result = await updater.check_once()
        return updater, bot, result, await updater.config.last_sha()

    updater, bot, result, stored_sha = asyncio.run(scenario())

    assert result.startswith("updated"), result
    assert (base / "enigmic/__init__.py").read_text() == "NEW = True\n"
    assert (base / "updater/__init__.py").exists(), "a package can be installed fresh"
    assert bot.unloaded == ["enigmic"], "only loaded packages reload"
    assert bot.loaded_specs == ["spec:enigmic"]
    assert state["pip"] == ["pillow"], "info.json requirements go through pip"
    assert stored_sha == SHA_A
    assert not (base / core.STAGING_DIRNAME / f"{SHA_A}.zip").exists(), "archive cleaned up"


def test_same_sha_means_no_work(env):
    base, state = env

    async def scenario():
        updater, bot = make_updater(base, state)
        await updater.config.managed.set(["enigmic", "updater"])
        await updater.check_once()
        baseline = list(bot.unloaded)
        second = await updater.check_once()
        return second, baseline, bot.unloaded

    second, baseline, after = asyncio.run(scenario())
    assert second == "already up to date"
    assert after == baseline, "no reload without a new commit"


def test_new_commit_after_convergence_updates_again(env):
    base, state = env

    async def scenario():
        updater, bot = make_updater(base, state)
        await updater.config.managed.set(["enigmic", "updater"])
        await updater.check_once()
        state["sha"] = SHA_B
        state["zip"] = github_zip({**GOOD_ZIP_FILES, "enigmic/__init__.py": "NEWER = True\n"}, sha=SHA_B)
        result = await updater.check_once()
        return result, await updater.config.last_sha()

    result, stored = asyncio.run(scenario())
    assert result.startswith("updated")
    assert stored == SHA_B
    assert (base / "enigmic/__init__.py").read_text() == "NEWER = True\n"


def test_syntax_error_refuses_the_update_and_keeps_old_code(env):
    base, state = env
    state["zip"] = github_zip({"enigmic/__init__.py": "def broken(:\n"})

    async def scenario():
        updater, bot = make_updater(base, state)
        await updater.config.managed.set(["enigmic"])
        result = await updater.check_once()
        return result, bot.unloaded, await updater.config.last_sha()

    result, unloaded, stored_sha = asyncio.run(scenario())

    assert "refused" in result and "compile" in result
    assert (base / "enigmic/__init__.py").read_text() == "OLD = True\n", "old code must survive"
    assert unloaded == [], "nothing reloads on a refused update"
    assert stored_sha is None, "a refused sha must be retried next tick"
    assert any("refused" in note for note in state["announced"]), "the refusal is announced"


def test_unreachable_github_is_reported_not_raised(env):
    base, state = env

    async def scenario():
        updater, bot = make_updater(base, state)

        async def failing_fetch(repo, branch):
            raise RuntimeError("GitHub answered 403")

        updater._fetch_sha = failing_fetch
        return await updater.check_once()

    result = asyncio.run(scenario())
    assert "could not reach GitHub" in result
    assert (base / "enigmic/__init__.py").read_text() == "OLD = True\n"


def test_pip_failure_is_reported_but_never_blocks_the_code_fix(env):
    base, state = env

    async def scenario():
        updater, bot = make_updater(base, state)
        await updater.config.managed.set(["enigmic"])

        async def failing_pip(requirement):
            return False, "no compiler on this machine"

        updater._pip_install = failing_pip
        return await updater.check_once()

    result = asyncio.run(scenario())
    assert result.startswith("updated"), "a pip hiccup must not block the code update"
    assert any("pip install pillow" in note for note in state["announced"])


def test_self_reload_is_detached_and_last(env):
    base, state = env

    async def scenario():
        updater, bot = make_updater(base, state, loaded=("enigmic", "updater"))
        await updater.config.managed.set(["enigmic", "updater"])

        order = []
        real = updater._reload_one

        async def tracking(pkg):
            order.append(pkg)
            return await real(pkg)

        updater._reload_one = tracking
        result = await updater.check_once()
        in_band = list(order)
        # Give the detached self-reload task its turn on the loop.
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return result, in_band, order

    result, in_band, order = asyncio.run(scenario())
    assert result.startswith("updated")
    assert in_band == ["enigmic"], (
        "the self-reload must not run before check_once has returned — in real Red "
        "it tears down this cog and cancels the task still finishing the update"
    )
    assert order == ["enigmic", "updater"], "self-reload runs last, detached"


def test_reload_failure_is_announced_not_swallowed(env):
    base, state = env

    async def scenario():
        updater, bot = make_updater(base, state)
        await updater.config.managed.set(["enigmic"])

        async def exploding_unload(name):
            raise RuntimeError("gateway hiccup")

        bot.unload_extension = exploding_unload
        return await updater.check_once()

    result = asyncio.run(scenario())
    assert result.startswith("updated"), "files still land even when a reload fails"
    assert any("reloading `enigmic` failed" in note for note in state["announced"])


def test_unloaded_package_files_update_without_a_reload(env):
    # The owner may keep a managed cog unloaded; its files must still track
    # main so a later [p]load gets current code.
    base, state = env

    async def scenario():
        updater, bot = make_updater(base, state, loaded=())
        await updater.config.managed.set(["enigmic", "updater"])
        result = await updater.check_once()
        return result, bot.unloaded

    result, unloaded = asyncio.run(scenario())
    assert result.startswith("updated")
    assert unloaded == []
    assert (base / "enigmic/__init__.py").read_text() == "NEW = True\n"
