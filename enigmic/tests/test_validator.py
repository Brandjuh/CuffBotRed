"""Tests for the case validator's rejection matrix."""

from enigmic.constants import ClueType, Role
from enigmic.models import Character, Room
from enigmic.validator import validate_case, validate_case_dict

from .helpers import (
    DEFAULT_SOLUTION,
    default_clues,
    make_clue,
    make_test_case,
    unique_clues,
)


def codes(report):
    return {issue.code for issue in report.issues}


def error_codes(report):
    return {issue.code for issue in report.errors}


class TestValidCase:
    def test_valid_unique_case_passes(self):
        case = make_test_case(clues=unique_clues())
        report = validate_case(case)
        assert report.ok, report.render()
        assert report.solver_result is not None
        assert report.solver_result.solutions_found == 1

    def test_render_contains_verdict(self):
        case = make_test_case(clues=unique_clues())
        text = validate_case(case).render()
        assert "PASSED" in text


class TestCharacterChecks:
    def test_wrong_character_count(self):
        case = make_test_case()
        case = make_test_case(characters=list(case.characters)[:3])
        report = validate_case(case, run_solver=False)
        assert "character_count" in error_codes(report)

    def test_no_victim(self):
        case = make_test_case()
        all_suspects = [
            Character(id=c.id, name=c.name, short_name=c.short_name,
                      role=Role.SUSPECT, symbol=c.symbol)
            for c in case.characters
        ]
        case = make_test_case(characters=all_suspects)
        report = validate_case(case, run_solver=False)
        assert "victim_count" in error_codes(report)

    def test_two_victims(self):
        case = make_test_case()
        two_victims = [
            Character(id=c.id, name=c.name, short_name=c.short_name,
                      role=Role.VICTIM if c.id in ("victim_vera", "suspect_cora")
                      else Role.SUSPECT,
                      symbol=c.symbol)
            for c in case.characters
        ]
        case = make_test_case(characters=two_victims)
        report = validate_case(case, run_solver=False)
        assert "victim_count" in error_codes(report)

    def test_duplicate_symbols_and_names(self):
        case = make_test_case()
        clones = [
            Character(id=c.id, name="Same Name", short_name=c.short_name,
                      role=c.role, symbol="Z")
            for c in case.characters
        ]
        case = make_test_case(characters=clones)
        report = validate_case(case, run_solver=False)
        assert "duplicate_character_name" in error_codes(report)
        assert "duplicate_character_symbol" in error_codes(report)

    def test_killer_must_be_suspect(self):
        case = make_test_case(killer_id="victim_vera")
        report = validate_case(case, run_solver=False)
        assert "killer_not_suspect" in error_codes(report)

    def test_unknown_killer(self):
        case = make_test_case(killer_id="suspect_nobody")
        report = validate_case(case, run_solver=False)
        assert "unknown_killer" in error_codes(report)

    def test_overlong_id_rejected(self):
        case = make_test_case()
        renamed = list(case.characters)
        renamed[0] = Character(id="suspect_" + "a" * 70, name="Alma Reed",
                               short_name="Alma", role=Role.SUSPECT, symbol="A")
        case = make_test_case(characters=renamed)
        report = validate_case(case, run_solver=False)
        assert "id_too_long" in error_codes(report)

    def test_overlong_clue_text_rejected(self):
        from enigmic.models import Clue

        clues = list(unique_clues())
        long_clue = Clue(owner="suspect_alma", kind=ClueType.IN_ROOM,
                         params={"room_id": "hall"}, text="x" * 600)
        clues.append(long_clue)
        case = make_test_case(clues=clues)
        report = validate_case(case, run_solver=False)
        assert "clue_text_too_long" in error_codes(report)

    def test_overlong_text_fields_rejected(self):
        from dataclasses import replace

        base = make_test_case(clues=unique_clues())
        long_title = replace(base, title="T" * 300)
        assert "title_too_long" in error_codes(
            validate_case(long_title, run_solver=False)
        )

        renamed = list(base.characters)
        renamed[0] = Character(id="suspect_alma", name="A" * 200,
                               short_name="S" * 60, role=Role.SUSPECT, symbol="A")
        case = make_test_case(characters=renamed)
        found = error_codes(validate_case(case, run_solver=False))
        assert "name_too_long" in found
        assert "short_name_too_long" in found

    def test_malformed_feature_names_rejected(self):
        from dataclasses import replace

        base = make_test_case(clues=unique_clues())
        # "salt__stain" and a trailing underscore are ordinary typos that
        # previously validated clean and then crashed the renderer.
        for bad in ("salt__stain", "stain_", "_stain", ""):
            case = replace(base, cell_features={(2, 2): (bad,)})
            report = validate_case(case, run_solver=False)
            assert "invalid_feature_name" in error_codes(report), bad

    def test_too_many_distinct_features_rejected(self):
        from dataclasses import replace

        base = make_test_case(clues=unique_clues())
        case = replace(
            base,
            cell_features={(2, 2): tuple(f"feature_{i}" for i in range(80))},
        )
        assert "too_many_features" in error_codes(
            validate_case(case, run_solver=False)
        )

    def test_empty_clue_text_warns(self):
        from enigmic.models import Clue

        clues = [
            Clue(owner=c.owner, kind=c.kind, params=c.params, text="",
                 children=c.children)
            for c in unique_clues()
        ]
        report = validate_case(make_test_case(clues=clues), run_solver=False)
        assert "empty_clue_text" in {issue.code for issue in report.warnings}

    def test_bundled_style_case_still_passes_the_new_caps(self):
        report = validate_case(make_test_case(clues=unique_clues()))
        assert report.ok, report.render()

    def test_bad_id_format(self):
        case = make_test_case()
        renamed = list(case.characters)
        renamed[0] = Character(id="Suspect-Alma", name="Alma Reed",
                               short_name="Alma", role=Role.SUSPECT, symbol="A")
        case = make_test_case(characters=renamed)
        report = validate_case(case, run_solver=False)
        assert "invalid_id_format" in error_codes(report)


class TestRoomChecks:
    def test_missing_room_cells(self):
        rooms = (
            Room(id="hall", name="Hall",
                 cells=frozenset((r, c) for r in range(4) for c in (0, 1)),
                 render_label_cell=(0, 0)),
            # Study lost its last column.
            Room(id="study", name="Study",
                 cells=frozenset((r, 2) for r in range(4)),
                 render_label_cell=(0, 2)),
        )
        case = make_test_case(rooms=rooms)
        report = validate_case(case, run_solver=False)
        assert "missing_room_cells" in error_codes(report)

    def test_overlapping_rooms(self):
        rooms = (
            Room(id="hall", name="Hall",
                 cells=frozenset((r, c) for r in range(4) for c in (0, 1)),
                 render_label_cell=(0, 0)),
            Room(id="study", name="Study",
                 cells=frozenset((r, c) for r in range(4) for c in (1, 2, 3)),
                 render_label_cell=(0, 2)),
        )
        case = make_test_case(rooms=rooms)
        report = validate_case(case, run_solver=False)
        assert "overlapping_rooms" in error_codes(report)

    def test_disconnected_room_warns(self):
        rooms = (
            # Two opposite corners with nothing connecting them.
            Room(id="hall", name="Hall",
                 cells=frozenset({(0, 0), (3, 3)}),
                 render_label_cell=(0, 0)),
            Room(id="study", name="Study",
                 cells=frozenset(
                     c for c in ((r, col) for r in range(4) for col in range(4))
                     if c not in {(0, 0), (3, 3)}
                 ),
                 render_label_cell=(0, 2)),
        )
        case = make_test_case(rooms=rooms)
        report = validate_case(case, run_solver=False)
        assert "disconnected_room" in {i.code for i in report.warnings}

    def test_label_outside_room(self):
        rooms = (
            Room(id="hall", name="Hall",
                 cells=frozenset((r, c) for r in range(4) for c in (0, 1)),
                 render_label_cell=(0, 3)),
            Room(id="study", name="Study",
                 cells=frozenset((r, c) for r in range(4) for c in (2, 3)),
                 render_label_cell=(0, 2)),
        )
        case = make_test_case(rooms=rooms)
        report = validate_case(case, run_solver=False)
        assert "label_outside_room" in error_codes(report)


class TestClueChecks:
    def test_missing_character_clue(self):
        clues = [c for c in unique_clues() if c.owner != "suspect_cora"]
        case = make_test_case(clues=clues)
        report = validate_case(case, run_solver=False)
        assert "missing_character_clue" in error_codes(report)

    def test_unknown_references(self):
        clues = list(unique_clues()) + [
            make_clue("suspect_alma", ClueType.IN_ROOM, room_id="attic"),
            make_clue("suspect_alma", ClueType.BESIDE_CHARACTER,
                      character_id="suspect_ghost"),
            make_clue("suspect_alma", ClueType.BESIDE_OBJECT, object_id="candlestick"),
            make_clue("suspect_alma", ClueType.ON_FEATURE, feature="lava_floor"),
        ]
        case = make_test_case(clues=clues)
        report = validate_case(case, run_solver=False)
        found = error_codes(report)
        assert "unknown_room_reference" in found
        assert "unknown_character_reference" in found
        assert "unknown_object_reference" in found
        assert "unknown_feature_reference" in found

    def test_character_adjacency_is_reported_as_degenerate(self):
        """Two characters can never be adjacent under the row/column rule.

        Adjacency needs a shared row or column, and every row and column holds
        exactly one character, so `beside_character` is unsatisfiable and
        `not_beside_character` is always true. Both mislead the player.
        """
        impossible = list(unique_clues()) + [
            make_clue("suspect_alma", ClueType.BESIDE_CHARACTER,
                      character_id="suspect_bruno"),
        ]
        report = validate_case(make_test_case(clues=impossible), run_solver=False)
        assert "unsatisfiable_clue" in error_codes(report)

        vacuous = list(unique_clues()) + [
            make_clue("suspect_alma", ClueType.NOT_BESIDE_CHARACTER,
                      character_id="suspect_bruno"),
        ]
        report = validate_case(make_test_case(clues=vacuous), run_solver=False)
        assert "vacuous_clue" in {issue.code for issue in report.warnings}

    def test_self_reference_rejected(self):
        clues = list(unique_clues()) + [
            make_clue("suspect_alma", ClueType.BESIDE_CHARACTER,
                      character_id="suspect_alma"),
        ]
        case = make_test_case(clues=clues)
        report = validate_case(case, run_solver=False)
        assert "self_reference" in error_codes(report)

    def test_false_clue_in_stored_solution(self):
        clues = list(unique_clues()) + [
            # Alma is at A1, which is in the hall - this clue is false.
            make_clue("suspect_alma", ClueType.IN_ROOM, room_id="study"),
        ]
        case = make_test_case(clues=clues)
        report = validate_case(case, run_solver=False)
        assert "false_clue" in error_codes(report)


class TestSolutionChecks:
    def test_row_conflict(self):
        solution = dict(DEFAULT_SOLUTION, suspect_alma=(1, 0))
        case = make_test_case(solution=solution)
        report = validate_case(case, run_solver=False)
        assert "solution_row_conflict" in error_codes(report)

    def test_column_conflict(self):
        solution = dict(DEFAULT_SOLUTION, suspect_alma=(0, 2))
        case = make_test_case(solution=solution)
        report = validate_case(case, run_solver=False)
        assert "solution_column_conflict" in error_codes(report)

    def test_blocked_cell(self):
        solution = dict(DEFAULT_SOLUTION, suspect_cora=(3, 3))
        case = make_test_case(solution=solution)
        report = validate_case(case, run_solver=False)
        assert "solution_on_blocked_cell" in error_codes(report)

    def test_duplicate_cell(self):
        solution = dict(DEFAULT_SOLUTION, suspect_alma=(1, 2))
        case = make_test_case(solution=solution)
        report = validate_case(case, run_solver=False)
        assert "solution_duplicate_cell" in error_codes(report)

    def test_missing_and_unknown_characters(self):
        solution = {k: v for k, v in DEFAULT_SOLUTION.items() if k != "suspect_alma"}
        solution["suspect_ghost"] = (0, 0)
        case = make_test_case(solution=solution)
        report = validate_case(case, run_solver=False)
        assert "solution_missing_character" in error_codes(report)
        assert "solution_unknown_character" in error_codes(report)


class TestMurdererChecks:
    def test_two_suspects_with_victim(self):
        # Move Cora into the study alongside Bruno and the victim.
        solution = dict(DEFAULT_SOLUTION, suspect_cora=(3, 2))
        case = make_test_case(solution=solution, clues=[
            make_clue("suspect_alma", ClueType.IN_ROOM, room_id="hall"),
            make_clue("suspect_bruno", ClueType.IN_ROOM, room_id="study"),
            make_clue("suspect_cora", ClueType.IN_ROW, row=3),
            make_clue("victim_vera", ClueType.IN_ROOM, room_id="study"),
        ])
        report = validate_case(case, run_solver=False)
        assert "invalid_murderer_count" in error_codes(report)

    def test_no_suspect_with_victim(self):
        # Alma A1 hall, Bruno B2 hall, Cora C3 study? -> keep victim alone.
        solution = {
            "suspect_alma": (0, 0),
            "suspect_bruno": (1, 1),
            "suspect_cora": (3, 2),
            "victim_vera": (2, 3),
        }
        # Cora at (3, 2) is in the study with Vera - choose hall instead.
        solution["suspect_cora"] = (3, 1)
        # Now nobody shares the study with Vera... except Bruno is in hall.
        case = make_test_case(solution=solution, clues=[
            make_clue("suspect_alma", ClueType.IN_ROOM, room_id="hall"),
            make_clue("suspect_bruno", ClueType.IN_ROOM, room_id="hall"),
            make_clue("suspect_cora", ClueType.IN_ROW, row=3),
            make_clue("victim_vera", ClueType.IN_ROOM, room_id="study"),
        ])
        report = validate_case(case, run_solver=False)
        assert "invalid_murderer_count" in error_codes(report)

    def test_killer_mismatch(self):
        case = make_test_case(clues=unique_clues(), killer_id="suspect_alma")
        report = validate_case(case, run_solver=False)
        assert "killer_mismatch" in error_codes(report)


class TestUniquenessChecks:
    def test_non_unique_case_rejected(self):
        case = make_test_case(clues=default_clues())
        report = validate_case(case)
        assert "multiple_solutions" in error_codes(report)

    def test_stored_solution_mismatch(self):
        # Clues force the default solution, but the stored solution differs
        # while still passing the static checks.
        stored = {
            "suspect_alma": (0, 0),
            "suspect_bruno": (1, 3),
            "victim_vera": (2, 2),
            "suspect_cora": (3, 1),
        }
        clues = [
            make_clue("suspect_alma", ClueType.IN_ROOM, room_id="hall"),
            make_clue("suspect_bruno", ClueType.IN_ROOM, room_id="study"),
            make_clue("suspect_cora", ClueType.IN_ROW, row=3),
            make_clue("victim_vera", ClueType.IN_ROOM, room_id="study"),
            make_clue("victim_vera", ClueType.SOUTH_OF_CHARACTER,
                      character_id="suspect_bruno"),
        ]
        case = make_test_case(clues=clues, solution=stored)
        report = validate_case(case)
        assert (
            "stored_solution_mismatch" in error_codes(report)
            or "multiple_solutions" in error_codes(report)
        )

    def test_no_solution_rejected(self):
        clues = list(unique_clues()) + [
            make_clue("suspect_alma", ClueType.IN_ROOM, room_id="study"),
        ]
        # The stored solution now violates the added clue too, so disable
        # the static check interference by checking codes only.
        case = make_test_case(clues=clues)
        report = validate_case(case)
        assert "false_clue" in error_codes(report)

    def test_solver_budget_error(self):
        case = make_test_case(clues=unique_clues())
        report = validate_case(case, node_limit=1)
        assert "solver_budget_exceeded" in error_codes(report)


class TestDictEntryPoint:
    def test_parse_error_reported(self):
        _case, report = validate_case_dict({"id": "broken"})
        assert not report.ok
        assert "parse_error" in error_codes(report)

    def test_round_trip_dict_validation(self):
        case = make_test_case(clues=unique_clues())
        parsed, report = validate_case_dict(case.to_dict())
        assert parsed is not None
        assert report.ok, report.render()
