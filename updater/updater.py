"""The CuffBotRed self-updater cog (S141).

The owner's mandate, carried over from the CuffBot era: *merges land on the
bot by themselves* — no ``[p]repo add``, no ``[p]cog update``, no shell. This
cog is the Red-flavoured rebuild of that bot's S127 updater:

* every ``interval`` minutes, ask GitHub for the branch head;
* on a new commit, download the archive **of that exact sha** (never "main",
  which can move mid-download), stage the managed packages, byte-compile them
  as a gate, swap them in with restorable backups, reload the loaded ones,
  and say so in the configured channel;
* any failure keeps the OLD code running and is reported once.

The cog updates ITSELF the same way. Self-reload runs last, detached, so the
running task never pulls its own code out from under itself — and if the
self-reload fails, the old updater keeps running until the next tick, which
is the recoverable direction (the CuffBot lesson: a self-repairing system
must never need itself to be working in order to be repaired).
"""

from __future__ import annotations

import asyncio
import contextlib
import subprocess
import sys
from pathlib import Path

import aiohttp
import discord
from redbot.core import Config, commands

from . import core

#: Where this cog lives; its parent is the local cog path the owner addpath'd,
#: which is exactly where every managed package sits.
BASE_PATH = Path(__file__).resolve().parents[1]

FIRST_CHECK_SECONDS = 120
USER_AGENT = "CuffBotRed-updater (+https://github.com/Brandjuh/CuffBotRed)"

DEFAULTS = {
    "enabled": True,
    "interval_minutes": 15,
    "repo": "Brandjuh/CuffBotRed",
    "branch": "main",
    "managed": ["enigmic", "updater"],
    "channel_id": None,
    "last_sha": None,
    "last_check": None,
    "last_result": "never ran",
}


class Updater(commands.Cog):
    """Keeps the local CuffBotRed cogs identical to the GitHub repository."""

    def __init__(
        self,
        bot,
        *,
        fetch_sha=None,
        fetch_zip=None,
        pip_install=None,
        base_path: Path = BASE_PATH,
    ):
        self.bot = bot
        self.config = Config.get_conf(self, identifier=0xC0FFEE_D0, force_registration=True)
        self.config.register_global(**DEFAULTS)
        self._base_path = base_path
        self._session: aiohttp.ClientSession | None = None
        self._task: asyncio.Task | None = None
        self._busy = asyncio.Lock()
        # Injectable seams (the CuffBot io-engine pattern): tests drive a full
        # update end to end with no network and no pip.
        self._fetch_sha = fetch_sha or self._fetch_sha_live
        self._fetch_zip = fetch_zip or self._fetch_zip_live
        self._pip_install = pip_install or self._pip_install_live

    # ── lifecycle ────────────────────────────────────────────────────────────

    async def cog_load(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def cog_unload(self) -> None:
        if self._task is not None:
            self._task.cancel()
        if self._session is not None:
            await self._session.close()

    async def _loop(self) -> None:
        await asyncio.sleep(FIRST_CHECK_SECONDS)
        while True:
            try:
                if await self.config.enabled():
                    await self.check_once()
            except asyncio.CancelledError:
                raise
            except Exception as error:  # never let one bad tick kill the loop
                await self._record(f"tick failed: {error}")
            minutes = max(5, int(await self.config.interval_minutes()))
            await asyncio.sleep(minutes * 60)

    # ── the update itself ────────────────────────────────────────────────────

    async def check_once(self) -> str:
        """One full check-and-apply pass. Returns a human-readable result."""
        async with self._busy:
            repo = await self.config.repo()
            branch = await self.config.branch()
            managed = list(await self.config.managed())
            try:
                remote_sha = await self._fetch_sha(repo, branch)
            except Exception as error:
                return await self._record(f"could not reach GitHub: {error}")

            local_sha = await self.config.last_sha()
            if not core.needs_update(local_sha, remote_sha):
                return await self._record("already up to date")

            plan = core.UpdatePlan(old_sha=local_sha, new_sha=remote_sha, managed=managed)
            try:
                await self._apply(plan, repo)
            except core.UpdateError as error:
                message = f"update {plan.short} refused — {error}. Old code keeps running."
                await self._announce(f"🚧 **Updater:** {message}")
                return await self._record(message)

            # The sha reflects what is ON DISK, so it is stored the moment the
            # swap lands — before any reload, which may cancel this very task.
            await self.config.last_sha.set(remote_sha)

            me = __package__.split(".")[0] if __package__ else "updater"
            reloaded = []
            for pkg in [p for p in managed if p != me]:
                if await self._reload_one(pkg):
                    reloaded.append(pkg)
            self_pending = me in managed and me in getattr(self.bot, "extensions", {})
            if self_pending:
                reloaded.append(f"{me} (last, detached)")

            await self._announce(
                f"🔄 **Updated {plan.short}** — reloaded: {', '.join(reloaded) or 'nothing loaded yet'}."
            )
            result = await self._record(f"updated {plan.short}")
            if self_pending:
                # Scheduled only when EVERYTHING else is done: reloading this
                # package tears down this cog (cog_unload cancels the loop
                # task), so nothing may still be pending when it fires.
                asyncio.get_running_loop().call_soon(
                    lambda: asyncio.create_task(self._reload_one(me))
                )
            return result

    async def _apply(self, plan: core.UpdatePlan, repo: str) -> list[str]:
        staging = self._base_path / core.STAGING_DIRNAME
        zip_path = staging / f"{plan.new_sha}.zip"
        staging.mkdir(parents=True, exist_ok=True)
        zip_path.write_bytes(await self._fetch_zip(repo, plan.new_sha))

        plan.staged = core.extract_packages(zip_path, plan.managed, staging)

        for staged in plan.staged:
            errors = core.compile_gate(staged.path)
            if errors:
                raise core.UpdateError("compile", f"{staged.package}: {errors[0]}")

        # Requirements are best-effort: a pip hiccup must not block a code fix
        # (the Downloader would have the same failure mode); it is reported.
        for staged in plan.staged:
            for requirement in core.read_requirements(staged.path):
                ok, detail = await self._pip_install(requirement)
                if not ok:
                    await self._announce(
                        f"⚠️ **Updater:** `pip install {requirement}` failed — {detail}"
                    )

        swapped: list[core.SwapOutcome] = []
        try:
            for staged in plan.staged:
                swapped.append(core.swap_in(staged.path, self._base_path / staged.package))
        except core.UpdateError:
            problems = core.restore_backups(self._base_path, swapped)
            if problems:  # pragma: no cover - fs failure of last resort
                await self._announce(
                    "🚨 **Updater:** swap failed AND restore hit errors: " + "; ".join(problems)
                )
            raise
        core.discard_backups(self._base_path, plan.managed)
        with contextlib.suppress(OSError):
            zip_path.unlink()

    async def _reload_one(self, pkg: str) -> bool:
        if pkg not in getattr(self.bot, "extensions", {}):
            return False
        try:
            await self.bot.unload_extension(pkg)
            # Red's own reload path purges the package from sys.modules before
            # loading, so the fresh files are what actually gets imported.
            for name in [m for m in sys.modules if m == pkg or m.startswith(pkg + ".")]:
                del sys.modules[name]
            spec = await self.bot._cog_mgr.find_cog(pkg)
            if spec is None:
                await self._announce(f"🚨 **Updater:** `{pkg}` unloaded but its path is gone.")
                return False
            await self.bot.load_extension(spec)
            with contextlib.suppress(Exception):
                await self.bot.add_loaded_package(pkg)
            return True
        except Exception as error:
            await self._announce(f"🚨 **Updater:** reloading `{pkg}` failed — {error}")
            return False

    # ── live seams ───────────────────────────────────────────────────────────

    async def _http(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(headers={"User-Agent": USER_AGENT})
        return self._session

    async def _fetch_sha_live(self, repo: str, branch: str) -> str:
        session = await self._http()
        url = f"https://api.github.com/repos/{repo}/commits/{branch}"
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
            if resp.status != 200:
                raise RuntimeError(f"GitHub answered {resp.status} for {url}")
            data = await resp.json()
        sha = data.get("sha")
        if not isinstance(sha, str) or len(sha) < 7:
            raise RuntimeError("GitHub's answer carried no commit sha")
        return sha

    async def _fetch_zip_live(self, repo: str, sha: str) -> bytes:
        session = await self._http()
        url = f"https://codeload.github.com/{repo}/zip/{sha}"
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=180)) as resp:
            if resp.status != 200:
                raise RuntimeError(f"archive download answered {resp.status}")
            return await resp.read()

    async def _pip_install_live(self, requirement: str) -> tuple[bool, str]:
        def run() -> tuple[bool, str]:
            proc = subprocess.run(
                [sys.executable, "-m", "pip", "install", "--upgrade", requirement],
                capture_output=True,
                text=True,
                timeout=180,
            )
            tail = (proc.stderr or proc.stdout or "").strip().splitlines()
            return proc.returncode == 0, tail[-1] if tail else ""

        try:
            return await asyncio.get_running_loop().run_in_executor(None, run)
        except Exception as error:
            return False, str(error)

    # ── reporting ────────────────────────────────────────────────────────────

    async def _record(self, result: str) -> str:
        await self.config.last_result.set(result)
        await self.config.last_check.set(discord.utils.utcnow().timestamp())
        return result

    async def _announce(self, message: str) -> None:
        channel_id = await self.config.channel_id()
        if not channel_id:
            return
        channel = self.bot.get_channel(int(channel_id))
        if channel is None:
            return
        with contextlib.suppress(discord.DiscordException):
            await channel.send(message, allowed_mentions=discord.AllowedMentions.none())

    # ── owner surface ────────────────────────────────────────────────────────

    @commands.group(name="cogupdater")
    @commands.is_owner()
    async def cogupdater(self, ctx: commands.Context) -> None:
        """The self-updater: merges to GitHub land here by themselves."""

    @cogupdater.command(name="status")
    async def cogupdater_status(self, ctx: commands.Context) -> None:
        """What the updater knows right now."""
        sha = await self.config.last_sha()
        checked = await self.config.last_check()
        lines = [
            f"**Enabled:** {'yes' if await self.config.enabled() else 'no'}",
            f"**Repository:** {await self.config.repo()} @ {await self.config.branch()}",
            f"**Managed cogs:** {', '.join(await self.config.managed())}",
            f"**Interval:** every {await self.config.interval_minutes()} minutes",
            f"**Installed commit:** `{(sha or 'unknown')[:7]}`",
            f"**Last check:** {f'<t:{int(checked)}:R>' if checked else 'never'}"
            f" — {await self.config.last_result()}",
        ]
        channel_id = await self.config.channel_id()
        lines.append(f"**Announcements:** {f'<#{channel_id}>' if channel_id else 'off (log only)'}")
        await ctx.send("\n".join(lines))

    @cogupdater.command(name="check")
    async def cogupdater_check(self, ctx: commands.Context) -> None:
        """Check GitHub right now instead of waiting for the next tick."""
        async with ctx.typing():
            result = await self.check_once()
        await ctx.send(f"🔎 {result}")

    @cogupdater.command(name="channel")
    async def cogupdater_channel(
        self, ctx: commands.Context, channel: discord.TextChannel | None = None
    ) -> None:
        """Announce updates in a channel; omit the channel to turn it off."""
        await self.config.channel_id.set(channel.id if channel else None)
        await ctx.send(
            f"📣 Announcements go to {channel.mention}." if channel else "📴 Announcements off."
        )

    @cogupdater.command(name="interval")
    async def cogupdater_interval(self, ctx: commands.Context, minutes: int) -> None:
        """How often to check GitHub (minimum 5 minutes)."""
        minutes = max(5, minutes)
        await self.config.interval_minutes.set(minutes)
        await ctx.send(f"⏱️ Checking every {minutes} minutes from the next tick.")

    @cogupdater.command(name="enable")
    async def cogupdater_enable(self, ctx: commands.Context, on_off: bool) -> None:
        """Turn the automatic checks on or off."""
        await self.config.enabled.set(on_off)
        await ctx.send("✅ Automatic updates on." if on_off else "⏸️ Automatic updates off.")
