"""Integration tests that exercise the Discord layer against a real Red install.

These tests are skipped when redbot/discord.py are not installed, so the pure
game-logic suite still runs in a bare environment.  When Red *is* available
they instantiate the cog with a real ``Config`` (backed by a temporary data
directory) and assert the Discord payload limits that only bite at runtime:
application-command conversion, component limits, and embed limits.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

discord = pytest.importorskip("discord")
redbot = pytest.importorskip("redbot")

from enigmic.constants import CASES_DIR, GameStatus  # noqa: E402
from enigmic.constraints import CaseGeometry  # noqa: E402
from enigmic.models import ActiveGame, iter_case_files, load_case_file  # noqa: E402

# Discord's documented payload limits.
MAX_EMBED_TOTAL = 6000
MAX_EMBED_TITLE = 256
MAX_EMBED_DESCRIPTION = 4096
MAX_EMBED_FIELDS = 25
MAX_FIELD_NAME = 256
MAX_FIELD_VALUE = 1024
MAX_CUSTOM_ID = 100
MAX_SELECT_OPTIONS = 25
MAX_OPTION_TEXT = 100
MAX_ACTION_ROWS = 5
MAX_ROW_BUTTONS = 5
MAX_MODAL_TITLE = 45
MAX_INPUT_LABEL = 45
MAX_APP_DESCRIPTION = 100

EXPECTED_PLAYER_COMMANDS = {
    "enigmic", "enigmic start", "enigmic daily", "enigmic daily leaderboard",
    "enigmic daily status", "enigmic resume", "enigmic board", "enigmic place",
    "enigmic remove", "enigmic mark", "enigmic note", "enigmic clear",
    "enigmic undo", "enigmic hint", "enigmic submit", "enigmic abandon",
    "enigmic rules", "enigmic cases", "enigmic stats", "enigmic leaderboard",
}

EXPECTED_ADMIN_COMMANDS = {
    "enigmicset", "enigmicset enabled", "enigmicset channel",
    "enigmicset channel add", "enigmicset channel remove",
    "enigmicset channel list", "enigmicset hints", "enigmicset hintlimit",
    "enigmicset feedback", "enigmicset timeout", "enigmicset timezone",
    "enigmicset daily", "enigmicset showsettings", "enigmicset case",
    "enigmicset case list", "enigmicset case info", "enigmicset case import",
    "enigmicset case export", "enigmicset case validate",
    "enigmicset case remove", "enigmicset case enable",
    "enigmicset case disable",
}


@pytest.fixture()
def cog(tmp_path):
    """A real Enigmic cog backed by Config in a temporary data directory."""
    from redbot.core import data_manager

    original = getattr(data_manager, "basic_config", None)
    data_manager.basic_config = dict(data_manager.basic_config_default)
    data_manager.basic_config["DATA_PATH"] = str(tmp_path)

    from redbot.core import config as config_module

    from enigmic.enigmic import Enigmic

    # A fresh Config cache keeps each test isolated from the others.
    config_module._config_cache = {}
    bot = MagicMock()
    bot.wait_until_red_ready = AsyncMock()
    instance = Enigmic(bot)
    asyncio.run(instance._load_bundled_cases())
    try:
        yield instance
    finally:
        if original is not None:
            data_manager.basic_config = original


def _all_commands(cog):
    for command in cog.__cog_commands__:
        yield command
        walker = getattr(command, "walk_commands", None)
        if walker is not None:
            yield from walker()


def _make_game(case, *, full: bool = False) -> ActiveGame:
    game = ActiveGame(
        guild_id=1, channel_id=2, player_id=3,
        case_id=case.id, game_id="a" * 32,
        started_at="2026-01-01T00:00:00+00:00",
        last_action_at="2026-01-01T00:00:00+00:00",
    )
    if full:
        game.placements = dict(case.solution)
        game.selected_character_id = case.characters[0].id
    return game


BUNDLED_CASES = [load_case_file(path) for path in iter_case_files(CASES_DIR)]
CASE_IDS = [case.id for case in BUNDLED_CASES]


class TestCommandRegistration:
    def test_all_expected_commands_exist(self, cog):
        names = {command.qualified_name for command in _all_commands(cog)}
        missing = (EXPECTED_PLAYER_COMMANDS | EXPECTED_ADMIN_COMMANDS) - names
        assert not missing, f"Commands missing from the cog: {sorted(missing)}"

    def test_app_command_descriptions_are_legal(self, cog):
        offenders = []
        for command in _all_commands(cog):
            app_command = getattr(command, "app_command", None)
            if app_command is None:
                continue
            description = app_command.description or ""
            if not 1 <= len(description) <= MAX_APP_DESCRIPTION:
                offenders.append((command.qualified_name, len(description)))
        assert not offenders, f"Illegal slash descriptions: {offenders}"

    def test_app_command_group_nesting_within_discord_limits(self, cog):
        # Discord allows group > subgroup > command only (two levels of nesting).
        for command in _all_commands(cog):
            depth = command.qualified_name.count(" ")
            assert depth <= 2, f"{command.qualified_name} nests too deeply"

    def test_every_admin_command_carries_its_own_permission_check(self, cog):
        """Group-level checks do not propagate on the hybrid slash path."""
        from redbot.core.commands.requires import PrivilegeLevel

        unprotected = []
        for command in _all_commands(cog):
            if not command.qualified_name.startswith("enigmicset"):
                continue
            requires = command.requires
            has_privilege = requires.privilege_level not in (
                None, PrivilegeLevel.NONE,
            )
            has_perms = bool(requires.user_perms)
            if not (has_privilege or has_perms):
                unprotected.append(command.qualified_name)
        assert not unprotected, (
            f"These admin commands have no permission requirement of their "
            f"own and are reachable by anyone over slash: {unprotected}"
        )

    def test_player_commands_are_guild_only(self, cog):
        # Games are stored per member, so they need a guild context.
        exempt = {"enigmic rules"}
        for command in _all_commands(cog):
            if not command.qualified_name.startswith("enigmic "):
                continue
            if command.qualified_name in exempt:
                continue
            checks = getattr(command, "checks", [])
            names = {getattr(check, "__qualname__", "") for check in checks}
            assert any("guild_only" in name for name in names), (
                f"{command.qualified_name} is not guild-only"
            )


class TestBundledCaseLoading:
    def test_cog_loads_every_bundled_case(self, cog):
        assert len(cog._bundled_cases) == 8
        assert set(cog._bundled_cases) == set(CASE_IDS)


@pytest.mark.parametrize("case", BUNDLED_CASES, ids=CASE_IDS)
class TestViewLimits:
    def test_view_respects_component_limits(self, cog, case):
        from enigmic.views import EnigmicGameView

        game = _make_game(case, full=True)
        view = EnigmicGameView(cog, game, case)
        try:
            rows = {}
            for item in view.children:
                assert len(item.custom_id) <= MAX_CUSTOM_ID, item.custom_id
                rows.setdefault(item.row, []).append(item)
            assert len(rows) <= MAX_ACTION_ROWS
            for row, items in rows.items():
                buttons = [i for i in items if isinstance(i, discord.ui.Button)]
                assert len(buttons) <= MAX_ROW_BUTTONS, f"row {row} overfull"
        finally:
            view.stop()

    def test_select_options_within_limits(self, cog, case):
        from enigmic.views import EnigmicGameView

        game = _make_game(case, full=True)
        view = EnigmicGameView(cog, game, case)
        try:
            selects = [
                item for item in view.children
                if isinstance(item, discord.ui.Select)
            ]
            assert len(selects) == 1
            options = selects[0].options
            assert 1 <= len(options) <= MAX_SELECT_OPTIONS
            for option in options:
                assert len(option.label) <= MAX_OPTION_TEXT
                assert len(option.value) <= MAX_OPTION_TEXT
                assert len(option.description or "") <= MAX_OPTION_TEXT
        finally:
            view.stop()

    def test_coordinate_modal_within_limits(self, cog, case):
        from enigmic.views import CoordinateModal

        async def noop(interaction, value):  # pragma: no cover - never invoked
            return None

        longest_character = max(
            case.characters, key=lambda character: len(character.short_name)
        )
        modal = CoordinateModal(
            f"Place {longest_character.short_name}", case.size, noop
        )
        assert len(modal.title) <= MAX_MODAL_TITLE
        for item in modal.children:
            # Read the wire payload instead of the deprecated `.label`
            # accessor. Suppressing the warning is not an option: discord.py's
            # warn_deprecated() sets simplefilter("always") itself right
            # before warning, so an outer "ignore" filter is always defeated.
            # The payload is also the truer assertion - it is literally what
            # Discord receives.
            payload = item.to_component_dict()
            assert len(payload["label"]) <= MAX_INPUT_LABEL
            assert len(payload.get("placeholder") or "") <= MAX_OPTION_TEXT


@pytest.mark.parametrize("case", BUNDLED_CASES, ids=CASE_IDS)
@pytest.mark.parametrize("full", [False, True], ids=["empty", "full"])
class TestEmbedLimits:
    def test_embed_within_discord_limits(self, cog, case, full):
        game = _make_game(case, full=full)
        if full:
            # Worst case: every free cell also carries a player X mark.
            geometry = CaseGeometry.from_case(case)
            occupied = set(game.placements.values())
            game.global_exclusions = {
                cell for cell in geometry.walkable if cell not in occupied
            }
        embed = cog._build_embed(game, case, "board.png")
        assert len(embed.title) <= MAX_EMBED_TITLE
        assert len(embed.description or "") <= MAX_EMBED_DESCRIPTION
        assert len(embed.fields) <= MAX_EMBED_FIELDS
        for field in embed.fields:
            assert len(field.name) <= MAX_FIELD_NAME, field.name
            assert len(field.value) <= MAX_FIELD_VALUE, field.name
        assert len(embed) <= MAX_EMBED_TOTAL, (
            f"{case.id} ({'full' if full else 'empty'}) embed is "
            f"{len(embed)} characters"
        )


class TestHostileCustomCase:
    """A case that passes validation must still produce legal Discord payloads."""

    def test_validated_case_with_maximal_text_stays_within_limits(self, cog):
        from dataclasses import replace

        from enigmic.models import Clue
        from enigmic.validator import MAX_CLUE_TEXT_LENGTH

        case = max(BUNDLED_CASES, key=lambda c: len(c.clues))
        # Push every clue's display text to the validator's maximum.
        padded = tuple(
            Clue(
                owner=clue.owner,
                kind=clue.kind,
                params=clue.params,
                text=(clue.text + " " + "x" * MAX_CLUE_TEXT_LENGTH)[
                    :MAX_CLUE_TEXT_LENGTH
                ],
                children=clue.children,
            )
            for clue in case.clues
        )
        hostile = replace(case, clues=padded, title="T" * 200)
        game = _make_game(hostile, full=True)
        embed = cog._build_embed(game, hostile, "board.png")
        assert len(embed.title) <= MAX_EMBED_TITLE
        assert len(embed.fields) <= MAX_EMBED_FIELDS
        for field in embed.fields:
            assert len(field.value) <= MAX_FIELD_VALUE
        assert len(embed) <= MAX_EMBED_TOTAL


class TestConfigSchemaRegressions:
    """Regressions that only reproduce against a real Config backend."""

    def test_member_data_is_readable_while_a_game_is_stored(self, cog):
        """`active_game` is a scalar default written as a dict.

        Reading the whole member group merges defaults and raises TypeError
        once a game exists, which took down `enigmic stats` for any player
        mid-case.  Every read must therefore go through the leaves.
        """
        case = BUNDLED_CASES[0]
        game = _make_game(case, full=True)

        async def scenario():
            member = cog.config.member_from_ids(1, 3)
            await member.active_game.set(game.to_dict())
            # The leaf reads the cog actually performs must all succeed.
            completed = await member.completed_cases()
            recent = await member.recent_case_ids()
            stored = await member.active_game()
            return completed, recent, stored

        completed, recent, stored = asyncio.run(scenario())
        assert completed == {}
        assert recent == []
        assert stored["case_id"] == case.id

    def test_case_selection_works_with_a_game_in_progress(self, cog):
        case = BUNDLED_CASES[0]
        game = _make_game(case, full=True)

        async def scenario():
            await cog.config.member_from_ids(1, 3).active_game.set(game.to_dict())
            # This is the path that crashed: it previously called .all().
            return await cog._pick_from_pool(1, 3, list(cog._bundled_cases))

        picked = asyncio.run(scenario())
        assert picked.id in cog._bundled_cases

    def test_daily_completion_is_recorded_in_every_guild(self, cog):
        """A player solving the daily in a second guild belongs on its board."""
        case = BUNDLED_CASES[0]

        async def scenario():
            for guild_id in (111, 222):
                game = _make_game(case, full=True)
                game.guild_id = guild_id
                game.daily_date = "2026-08-05"
                await cog._record_daily_completion(game, 61.0)
            return [
                await cog.config.guild_from_id(guild_id).daily_records()
                for guild_id in (111, 222)
            ]

        first, second = asyncio.run(scenario())
        assert "3" in (first.get("2026-08-05") or {})
        assert "3" in (second.get("2026-08-05") or {}), (
            "the second guild's daily leaderboard silently lost the completion"
        )

    def test_daily_replay_does_not_duplicate_the_personal_record(self, cog):
        case = BUNDLED_CASES[0]

        async def scenario():
            for seconds in (61.0, 10.0):
                game = _make_game(case, full=True)
                game.daily_date = "2026-08-05"
                await cog._record_daily_completion(game, seconds)
            user_conf = cog.config.user_from_id(3)
            return await user_conf.daily_records(), await user_conf.daily_current_streak()

        records, streak = asyncio.run(scenario())
        assert records["2026-08-05"]["seconds"] == 61.0, "replay overwrote the record"
        assert streak == 1, "replay inflated the streak"

    def test_deleting_user_data_removes_every_trace(self, cog):
        case = BUNDLED_CASES[0]
        game = _make_game(case, full=True)

        async def scenario():
            await cog.config.member_from_ids(1, 3).active_game.set(game.to_dict())
            await cog.config.user_from_id(3).total_started.set(5)
            async with cog.config.guild_from_id(1).daily_records() as records:
                records["2026-08-05"] = {"3": {"completed": True}}
            await cog.red_delete_data_for_user(requester="user", user_id=3)
            return (
                await cog.config.member_from_ids(1, 3).active_game(),
                await cog.config.user_from_id(3).total_started(),
                await cog.config.guild_from_id(1).daily_records(),
            )

        active, started, daily = asyncio.run(scenario())
        assert active is None
        assert started == 0
        assert "3" not in (daily.get("2026-08-05") or {})


class TestCacheIsolation:
    def test_geometry_cache_does_not_bleed_between_same_id_cases(self, cog):
        """Custom cases are per-guild, so an ID is not a unique cache key."""
        from dataclasses import replace

        first, second = BUNDLED_CASES[0], BUNDLED_CASES[1]
        disguised = replace(second, id=first.id, version=first.version)
        geometry_a = cog._geometry(first)
        geometry_b = cog._geometry(disguised)
        assert geometry_a is not geometry_b
        assert geometry_a.walkable != geometry_b.walkable or first.size != second.size

    def test_rendered_background_differs_for_same_id_cases(self, cog):
        pytest.importorskip("PIL")
        from dataclasses import replace

        from enigmic.renderer import render_board_png

        first, second = BUNDLED_CASES[0], BUNDLED_CASES[1]
        disguised = replace(second, id=first.id, version=first.version)
        png_a = render_board_png(first, cog._geometry(first))
        png_b = render_board_png(disguised, cog._geometry(disguised))
        assert png_a != png_b, "one case's board was served for another"


class TestGameStatePersistence:
    def test_active_game_round_trips_through_config_shape(self, cog):
        import json

        case = BUNDLED_CASES[0]
        game = _make_game(case, full=True)
        game.global_exclusions = {(0, 0), (1, 1)}
        game.character_exclusions = {case.characters[0].id: {(2, 2)}}
        game.history = [{"kind": "mark_x", "cell": [1, 1]}]
        game.status = GameStatus.ACTIVE

        # Config stores JSON, so the round trip must survive serialization.
        restored = ActiveGame.from_dict(json.loads(json.dumps(game.to_dict())))
        assert restored.placements == game.placements
        assert restored.global_exclusions == game.global_exclusions
        assert restored.character_exclusions == game.character_exclusions
        assert restored.history == game.history
        assert restored.status is GameStatus.ACTIVE
