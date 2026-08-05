"""Tests for the backtracking uniqueness solver."""

from enigmic.constants import ClueType
from enigmic.solver import SolverStatus, solve

from .helpers import (
    DEFAULT_SOLUTION,
    make_clue,
    make_test_case,
    unique_clues,
)

EXPECTED_COORDS = {
    "suspect_alma": "A1",
    "suspect_bruno": "C2",
    "victim_vera": "D3",
    "suspect_cora": "B4",
}


class TestUniqueSolution:
    def test_unique_case(self):
        case = make_test_case(clues=unique_clues())
        result = solve(case)
        assert result.status is SolverStatus.UNIQUE_SOLUTION
        assert result.solutions_found == 1
        assert result.first_solution == EXPECTED_COORDS
        assert result.all_solutions[0] == DEFAULT_SOLUTION
        assert result.nodes_visited > 0
        assert result.elapsed_seconds >= 0

    def test_solver_ignores_stored_solution(self):
        # Corrupt the stored solution; the solver must still derive the
        # correct arrangement purely from the clues.
        case = make_test_case(
            clues=unique_clues(),
            solution={
                "suspect_alma": (1, 0),
                "suspect_bruno": (0, 2),
                "victim_vera": (2, 3),
                "suspect_cora": (3, 1),
            },
        )
        result = solve(case)
        assert result.status is SolverStatus.UNIQUE_SOLUTION
        assert result.all_solutions[0] == DEFAULT_SOLUTION


class TestMultipleSolutions:
    def test_underconstrained_case(self):
        case = make_test_case()  # default clues are deliberately loose
        result = solve(case)
        assert result.status is SolverStatus.MULTIPLE_SOLUTIONS
        assert result.solutions_found == 2

    def test_stops_after_two_solutions(self):
        case = make_test_case()
        capped = solve(case, max_solutions=2)
        uncapped = solve(case, max_solutions=100)
        assert capped.solutions_found == 2
        assert uncapped.solutions_found > 2

    def test_every_reported_solution_is_valid(self):
        case = make_test_case()
        result = solve(case, max_solutions=100)
        for solution in result.all_solutions:
            rows = [cell[0] for cell in solution.values()]
            cols = [cell[1] for cell in solution.values()]
            assert len(set(rows)) == len(rows)
            assert len(set(cols)) == len(cols)
            for cell in solution.values():
                assert cell not in case.all_blocked_cells


class TestNoSolution:
    def test_contradictory_unary_clues(self):
        clues = list(unique_clues())
        clues.append(make_clue("suspect_alma", ClueType.IN_ROOM, room_id="study"))
        case = make_test_case(clues=clues)
        result = solve(case)
        assert result.status is SolverStatus.NO_SOLUTION
        assert result.solutions_found == 0
        assert result.first_solution is None

    def test_murderer_rule_rejects_second_suspect(self):
        # Force Cora into the study: every arrangement then has two suspects
        # in the victim's room, so the murderer rule leaves no solution.
        clues = list(unique_clues())
        clues.append(make_clue("suspect_cora", ClueType.IN_COLUMN, column=2))
        case = make_test_case(clues=clues)
        result = solve(case)
        assert result.status is SolverStatus.NO_SOLUTION


class TestFixedPlacements:
    def test_consistent_partial_placement(self):
        case = make_test_case(clues=unique_clues())
        result = solve(case, fixed={"suspect_bruno": (1, 2)})
        assert result.status is SolverStatus.UNIQUE_SOLUTION
        assert result.all_solutions[0] == DEFAULT_SOLUTION

    def test_contradictory_placement(self):
        case = make_test_case(clues=unique_clues())
        # Legal cell, but contradicts Bruno's in-study clue.
        result = solve(case, fixed={"suspect_bruno": (1, 0)})
        assert result.status is SolverStatus.NO_SOLUTION

    def test_blocked_cell_placement(self):
        case = make_test_case(clues=unique_clues())
        result = solve(case, fixed={"suspect_bruno": (3, 3)})
        assert result.status is SolverStatus.NO_SOLUTION

    def test_off_board_placements_report_no_solution(self):
        # solve() promises that an illegal fixed placement yields zero
        # solutions rather than raising, including for corrupted state.
        case = make_test_case(clues=unique_clues())
        for cell in [(-1, 0), (0, -1), (99, 99), (-5, -5)]:
            result = solve(case, fixed={"suspect_bruno": cell})
            assert result.status is SolverStatus.NO_SOLUTION, cell

    def test_unknown_character_rejected(self):
        case = make_test_case(clues=unique_clues())
        result = solve(case, fixed={"suspect_ghost": (0, 0)})
        assert result.status is SolverStatus.NO_SOLUTION

    def test_fixed_narrows_multiple_to_unique(self):
        # The loose default clues admit several arrangements; pinning Alma
        # and Bruno to their true cells leaves exactly one.
        case = make_test_case()
        result = solve(
            case,
            fixed={"suspect_alma": (0, 0), "suspect_bruno": (1, 2)},
        )
        assert result.status is SolverStatus.UNIQUE_SOLUTION
        assert result.all_solutions[0] == DEFAULT_SOLUTION


class TestBudgets:
    def test_node_limit_reports_timeout(self):
        case = make_test_case()
        result = solve(case, node_limit=1)
        assert result.status is SolverStatus.TIMEOUT

    def test_time_limit_reports_timeout(self):
        case = make_test_case()
        result = solve(case, time_limit=0.0)
        # With a zero deadline the first periodic check trips; with so few
        # nodes on a 4x4 board the search may also simply finish first.
        assert result.status in (
            SolverStatus.TIMEOUT,
            SolverStatus.MULTIPLE_SOLUTIONS,
        )


class TestHintEnumeration:
    def test_enumerated_solutions_agree_on_forced_characters(self):
        # With Alma fixed at her true cell, the loose case still has several
        # solutions; Cora is forced to B4 in all of them (murderer rule).
        case = make_test_case()
        result = solve(case, fixed={"suspect_alma": (0, 0)}, max_solutions=100)
        assert result.solutions_found >= 2
        cora_cells = {s["suspect_cora"] for s in result.all_solutions}
        assert cora_cells == {(3, 1)}
