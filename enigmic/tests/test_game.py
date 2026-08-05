"""Tests for the pure game-state logic: placements, marks, undo, hints."""

import pytest

from enigmic.constants import UNDO_HISTORY_LIMIT, GameMode, GameStatus, HintLevel
from enigmic.constraints import CaseGeometry
from enigmic.errors import InvalidMove
from enigmic.game import (
    check_submission,
    clear_mark,
    compute_hint,
    derive_murderer,
    mark_global_x,
    pick_daily_case,
    place_character,
    remove_character,
    toggle_character_note,
    undo_last_action,
)
from enigmic.models import ActiveGame

from .helpers import DEFAULT_SOLUTION, make_test_case, unique_clues


@pytest.fixture()
def case():
    return make_test_case(clues=unique_clues())


@pytest.fixture()
def geo(case):
    return CaseGeometry.from_case(case)


@pytest.fixture()
def game():
    return ActiveGame(
        guild_id=1, channel_id=2, player_id=3,
        case_id="test_case", game_id="abc123",
    )


class TestPlacement:
    def test_place_and_move(self, game, case, geo):
        message = place_character(game, case, geo, "suspect_alma", (0, 0))
        assert "Placed" in message
        assert game.placements["suspect_alma"] == (0, 0)
        message = place_character(game, case, geo, "suspect_alma", (1, 1))
        assert "Moved" in message
        assert game.placements["suspect_alma"] == (1, 1)

    def test_blocked_cell_rejected(self, game, case, geo):
        with pytest.raises(InvalidMove, match="blocked"):
            place_character(game, case, geo, "suspect_alma", (3, 3))
        # A movement-blocking object also blocks placement.
        with pytest.raises(InvalidMove, match="blocked"):
            place_character(game, case, geo, "suspect_alma", (3, 0))

    def test_occupied_cell_rejected(self, game, case, geo):
        place_character(game, case, geo, "suspect_alma", (0, 0))
        with pytest.raises(InvalidMove, match="occupied"):
            place_character(game, case, geo, "suspect_bruno", (0, 0))

    def test_row_conflict_rejected(self, game, case, geo):
        place_character(game, case, geo, "suspect_alma", (0, 0))
        with pytest.raises(InvalidMove, match="Row 1"):
            place_character(game, case, geo, "suspect_bruno", (0, 2))

    def test_column_conflict_rejected(self, game, case, geo):
        place_character(game, case, geo, "suspect_alma", (0, 0))
        with pytest.raises(InvalidMove, match="Column A"):
            place_character(game, case, geo, "suspect_bruno", (2, 0))

    def test_moving_frees_old_row_and_column(self, game, case, geo):
        place_character(game, case, geo, "suspect_alma", (0, 0))
        place_character(game, case, geo, "suspect_alma", (1, 1))
        # Row 0 and column 0 are free again.
        place_character(game, case, geo, "suspect_bruno", (0, 0))

    def test_unknown_character_rejected(self, game, case, geo):
        with pytest.raises(InvalidMove):
            place_character(game, case, geo, "suspect_ghost", (0, 0))

    def test_stale_placement_does_not_block_future_moves(self, game, case, geo):
        # A re-imported case may rename or drop a character while a game
        # holds its placement; that must not break every subsequent move.
        game.placements["suspect_vanished"] = (1, 1)
        message = place_character(game, case, geo, "suspect_alma", (0, 0))
        assert "Placed" in message
        assert game.placements["suspect_alma"] == (0, 0)

    def test_remove(self, game, case, geo):
        place_character(game, case, geo, "suspect_alma", (0, 0))
        message = remove_character(game, case, "suspect_alma")
        assert "Removed" in message
        assert "suspect_alma" not in game.placements

    def test_remove_unplaced_rejected(self, game, case):
        with pytest.raises(InvalidMove, match="not placed"):
            remove_character(game, case, "suspect_alma")

    def test_placing_on_x_mark_clears_it(self, game, case, geo):
        mark_global_x(game, geo, (0, 0))
        place_character(game, case, geo, "suspect_alma", (0, 0))
        assert (0, 0) not in game.global_exclusions
        # Undo restores both the empty cell and the X mark.
        undo_last_action(game)
        assert "suspect_alma" not in game.placements
        assert (0, 0) in game.global_exclusions


class TestMarks:
    def test_mark_and_clear(self, game, geo):
        mark_global_x(game, geo, (1, 1))
        assert (1, 1) in game.global_exclusions
        clear_mark(game, (1, 1))
        assert (1, 1) not in game.global_exclusions

    def test_mark_occupied_cell_rejected(self, game, case, geo):
        place_character(game, case, geo, "suspect_alma", (1, 1))
        with pytest.raises(InvalidMove, match="occupied"):
            mark_global_x(game, geo, (1, 1))

    def test_mark_blocked_cell_rejected(self, game, geo):
        with pytest.raises(InvalidMove, match="blocked"):
            mark_global_x(game, geo, (3, 3))

    def test_double_mark_rejected(self, game, geo):
        mark_global_x(game, geo, (1, 1))
        with pytest.raises(InvalidMove, match="already"):
            mark_global_x(game, geo, (1, 1))

    def test_clear_without_mark_rejected(self, game):
        with pytest.raises(InvalidMove, match="no mark"):
            clear_mark(game, (1, 1))

    def test_note_toggle(self, game, case):
        toggle_character_note(game, case, "suspect_alma", (2, 2))
        assert (2, 2) in game.character_exclusions["suspect_alma"]
        toggle_character_note(game, case, "suspect_alma", (2, 2))
        assert (2, 2) not in game.character_exclusions["suspect_alma"]

    def test_note_does_not_prevent_placement(self, game, case, geo):
        toggle_character_note(game, case, "suspect_alma", (0, 0))
        place_character(game, case, geo, "suspect_alma", (0, 0))
        assert game.placements["suspect_alma"] == (0, 0)

    def test_clear_prefers_selected_character_note(self, game, case, geo):
        game.selected_character_id = "suspect_alma"
        toggle_character_note(game, case, "suspect_alma", (1, 1))
        mark_global_x(game, geo, (1, 1))
        message = clear_mark(game, (1, 1))
        assert "note" in message
        assert (1, 1) in game.global_exclusions
        message = clear_mark(game, (1, 1))
        assert "X mark" in message
        assert (1, 1) not in game.global_exclusions


class TestUndo:
    def test_undo_place(self, game, case, geo):
        place_character(game, case, geo, "suspect_alma", (0, 0))
        undo_last_action(game)
        assert "suspect_alma" not in game.placements

    def test_undo_move_restores_previous_cell(self, game, case, geo):
        place_character(game, case, geo, "suspect_alma", (0, 0))
        place_character(game, case, geo, "suspect_alma", (1, 1))
        undo_last_action(game)
        assert game.placements["suspect_alma"] == (0, 0)

    def test_undo_remove(self, game, case, geo):
        place_character(game, case, geo, "suspect_alma", (0, 0))
        remove_character(game, case, "suspect_alma")
        undo_last_action(game)
        assert game.placements["suspect_alma"] == (0, 0)

    def test_undo_marks_and_notes(self, game, case, geo):
        mark_global_x(game, geo, (1, 1))
        undo_last_action(game)
        assert (1, 1) not in game.global_exclusions
        toggle_character_note(game, case, "suspect_alma", (2, 2))
        undo_last_action(game)
        assert (2, 2) not in game.character_exclusions.get("suspect_alma", set())

    def test_undo_clear_restores_x(self, game, geo):
        mark_global_x(game, geo, (1, 1))
        clear_mark(game, (1, 1))
        undo_last_action(game)
        assert (1, 1) in game.global_exclusions

    def test_undo_empty_history_rejected(self, game):
        with pytest.raises(InvalidMove, match="nothing to undo"):
            undo_last_action(game)

    def test_history_is_bounded(self, game, case, geo):
        for _ in range(UNDO_HISTORY_LIMIT + 20):
            place_character(game, case, geo, "suspect_alma", (0, 0))
            remove_character(game, case, "suspect_alma")
        assert len(game.history) == UNDO_HISTORY_LIMIT


class TestSubmission:
    def test_incomplete_submission(self, game, case, geo):
        place_character(game, case, geo, "suspect_alma", (0, 0))
        result = check_submission(game, case)
        assert not result.complete
        assert len(result.missing_character_ids) == 3

    def test_correct_submission(self, game, case, geo):
        for char_id, cell in DEFAULT_SOLUTION.items():
            place_character(game, case, geo, char_id, cell)
        result = check_submission(game, case)
        assert result.complete
        assert result.is_correct
        assert result.correct_count == 4

    def test_incorrect_submission_counts_correct_placements(self, game, case, geo):
        placements = dict(DEFAULT_SOLUTION)
        # Swap Bruno and Vera (both stay legal: rows/columns still unique).
        placements["suspect_bruno"], placements["victim_vera"] = (
            placements["victim_vera"],
            placements["suspect_bruno"],
        )
        for char_id, cell in placements.items():
            place_character(game, case, geo, char_id, cell)
        result = check_submission(game, case)
        assert result.complete
        assert not result.is_correct
        assert result.correct_count == 2
        assert set(result.incorrect_character_ids) == {"suspect_bruno", "victim_vera"}

    def test_derive_murderer(self, case, geo):
        assert derive_murderer(case, geo) == "suspect_bruno"


class TestHints:
    def test_elimination_hint(self, game, case, geo):
        hint = compute_hint(game, case, geo)
        assert hint.kind == "elimination"
        assert hint.level is HintLevel.ELIMINATION
        assert hint.character_id is not None
        assert hint.cell is not None
        # The eliminated cell must differ from that character's true cell.
        assert case.solution[hint.character_id] != hint.cell
        assert "cannot be in" in hint.message

    def test_forced_hint_after_first_hint(self, game, case, geo):
        game.hints_used = 1
        hint = compute_hint(game, case, geo)
        # The unique test case forces every character, so level 2 applies.
        assert hint.kind == "forced"
        assert hint.level is HintLevel.FORCED
        assert case.solution[hint.character_id] == hint.cell
        assert "must be in" in hint.message

    def test_reveal_hint_after_two_hints(self, game, case, geo):
        game.hints_used = 2
        hint = compute_hint(game, case, geo)
        assert hint.kind == "reveal"
        assert hint.level is HintLevel.REVEAL
        assert case.solution[hint.character_id] == hint.cell
        assert "Strong Hint" in hint.message

    def test_contradiction_hint(self, game, case, geo):
        # A legal placement that contradicts the clues: Bruno in the hall.
        place_character(game, case, geo, "suspect_bruno", (1, 0))
        hint = compute_hint(game, case, geo)
        assert hint.kind == "contradiction"
        assert "contradiction" in hint.message
        assert hint.character_id is None  # details hidden by default

    def test_contradiction_details_name_a_culprit(self, game, case, geo):
        place_character(game, case, geo, "suspect_bruno", (1, 0))
        hint = compute_hint(game, case, geo, show_contradiction_details=True)
        assert hint.character_id == "suspect_bruno"
        assert "Bruno" in hint.message

    def test_solved_board_hint(self, game, case, geo):
        for char_id, cell in DEFAULT_SOLUTION.items():
            place_character(game, case, geo, char_id, cell)
        hint = compute_hint(game, case, geo)
        assert hint.kind == "solved"

    def test_hints_ignore_notes_and_marks(self, game, case, geo):
        # Wrong player notes must not derail the solver-based hints.
        mark_global_x(game, geo, (0, 0))  # Alma's true cell
        game.hints_used = 1
        hint = compute_hint(game, case, geo)
        assert hint.kind == "forced"
        assert case.solution[hint.character_id] == hint.cell


class TestDailySelection:
    def test_deterministic(self):
        ids = ["case_a", "case_b", "case_c"]
        assert pick_daily_case(ids, "2026-08-03") == pick_daily_case(
            list(reversed(ids)), "2026-08-03"
        )

    def test_varies_by_date(self):
        ids = [f"case_{i}" for i in range(10)]
        picks = {pick_daily_case(ids, f"2026-08-{day:02d}") for day in range(1, 29)}
        assert len(picks) > 1

    def test_empty_pool(self):
        assert pick_daily_case([], "2026-08-03") is None


class TestActiveGameSerialization:
    def test_round_trip(self, game, case, geo):
        place_character(game, case, geo, "suspect_alma", (0, 0))
        mark_global_x(game, geo, (1, 1))
        toggle_character_note(game, case, "suspect_bruno", (2, 2))
        game.mode = GameMode.DAILY
        game.status = GameStatus.ACTIVE
        restored = ActiveGame.from_dict(game.to_dict())
        assert restored.placements == game.placements
        assert restored.global_exclusions == game.global_exclusions
        assert restored.character_exclusions == game.character_exclusions
        assert restored.mode is GameMode.DAILY
        assert restored.history == game.history
        # JSON round-trip must also survive (Config stores JSON).
        import json

        rehydrated = ActiveGame.from_dict(json.loads(json.dumps(game.to_dict())))
        assert rehydrated.placements == game.placements
        assert rehydrated.global_exclusions == game.global_exclusions
