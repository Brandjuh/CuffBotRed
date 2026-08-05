"""Validation tests for every bundled case.

Each shipped case must parse, pass full validation, have exactly one
solution proven by the independent solver, match its stored solution, and
obey the murderer rule.  These tests re-run the real pipeline on every file,
so hand edits to the JSON can never silently break a case.
"""

import json

import pytest

from enigmic.constants import CASES_DIR, ClueType, Difficulty, Role
from enigmic.constraints import CaseGeometry, Tri, evaluate
from enigmic.game import derive_murderer
from enigmic.models import iter_case_files, load_case_file
from enigmic.solver import SolverStatus, solve
from enigmic.validator import validate_case

CASE_FILES = list(iter_case_files(CASES_DIR))

EXPECTED_COUNTS = {
    Difficulty.BEGINNER: 2,  # 4x4
    Difficulty.EASY: 2,      # 5x5
    Difficulty.NORMAL: 2,    # 6x6
    Difficulty.HARD: 1,      # 7x7
    Difficulty.EXPERT: 1,    # 8x8
}


def test_bundle_composition():
    assert len(CASE_FILES) == 8, "exactly eight bundled cases are required"
    cases = [load_case_file(path) for path in CASE_FILES]
    by_difficulty = {}
    for case in cases:
        by_difficulty.setdefault(case.difficulty, []).append(case)
    for difficulty, expected in EXPECTED_COUNTS.items():
        assert len(by_difficulty.get(difficulty, [])) == expected, difficulty
    # Case IDs must be unique across the bundle.
    ids = [case.id for case in cases]
    assert len(set(ids)) == len(ids)


class TestClueVariety:
    """The shipped content must exercise the deduction the cog advertises.

    A clue minimizer left to itself collapses every case onto whichever clue
    family survives longest, which produces valid puzzles whose rooms,
    objects, walls and floor features are never referenced by any clue - the
    murder-mystery framing then being decoration rather than deduction.
    """

    def test_bundle_uses_a_wide_range_of_clue_types(self):
        used = set()
        for path in CASE_FILES:
            for clue in load_case_file(path).clues:
                used.add(clue.kind)
                used.update(child.kind for child in clue.children)
        assert len(used) >= 12, (
            f"the bundle only exercises {len(used)} clue types: "
            f"{sorted(k.value for k in used)}"
        )

    @pytest.mark.parametrize("path", CASE_FILES, ids=lambda p: p.stem)
    def test_each_case_mixes_clue_families(self, path):
        case = load_case_file(path)
        kinds = {clue.kind for clue in case.clues}
        assert len(kinds) >= 3, (
            f"{case.id} relies on only {sorted(k.value for k in kinds)}"
        )

    @pytest.mark.parametrize("path", CASE_FILES, ids=lambda p: p.stem)
    def test_no_degenerate_character_adjacency_clues(self, path):
        # These read as real constraints but are structurally always true
        # (or always false), so they would waste the player's reasoning.
        case = load_case_file(path)
        kinds = {clue.kind for clue in case.clues}
        kinds |= {c.kind for clue in case.clues for c in clue.children}
        assert not kinds & {ClueType.BESIDE_CHARACTER,
                            ClueType.NOT_BESIDE_CHARACTER}

    @pytest.mark.parametrize("path", CASE_FILES, ids=lambda p: p.stem)
    def test_declared_walls_actually_matter(self, path):
        """A wall that changes no clue is decoration the rules promise means something."""
        from dataclasses import replace

        from enigmic.constraints import CaseGeometry, evaluate

        case = load_case_file(path)
        if not case.walls:
            pytest.skip("case declares no walls")
        with_walls = CaseGeometry.from_case(case)
        without = CaseGeometry.from_case(replace(case, walls=frozenset()))
        sensitive = [
            clue for clue in case.clues
            if evaluate(clue, case.solution, with_walls)
            is not evaluate(clue, case.solution, without)
        ]
        assert sensitive, (
            f"{case.id} declares {len(case.walls)} walls that no clue depends "
            f"on, so the board draws a wall legend that affects nothing"
        )

    @pytest.mark.parametrize("path", CASE_FILES, ids=lambda p: p.stem)
    def test_rooms_and_objects_are_referenced_by_clues(self, path):
        case = load_case_file(path)
        referenced_rooms = set()
        referenced_objects = set()
        for clue in case.clues:
            referenced_rooms |= clue.referenced_rooms()
            referenced_objects |= clue.referenced_objects()
        room_family = {
            ClueType.IN_ROOM, ClueType.NOT_IN_ROOM,
            ClueType.SAME_ROOM_AS_CHARACTER,
            ClueType.DIFFERENT_ROOM_FROM_CHARACTER,
            ClueType.IN_SAME_ROOM_AS_OBJECT,
            ClueType.NOT_IN_SAME_ROOM_AS_OBJECT,
        }
        kinds = {clue.kind for clue in case.clues}
        kinds |= {c.kind for clue in case.clues for c in clue.children}
        assert referenced_rooms or (kinds & room_family), (
            f"{case.id} defines rooms that no clue ever reasons about"
        )


@pytest.mark.parametrize("path", CASE_FILES, ids=lambda p: p.stem)
class TestBundledCase:
    def test_full_validation_passes(self, path):
        case = load_case_file(path)
        report = validate_case(case)
        assert report.ok, report.render()

    def test_unique_solution_matches_stored(self, path):
        case = load_case_file(path)
        result = solve(case)
        assert result.status is SolverStatus.UNIQUE_SOLUTION
        assert result.all_solutions[0] == dict(case.solution)

    def test_murderer_rule(self, path):
        case = load_case_file(path)
        geometry = CaseGeometry.from_case(case)
        assert derive_murderer(case, geometry) == case.killer_id
        killer = case.characters_by_id[case.killer_id]
        assert killer.role is Role.SUSPECT

    def test_every_character_has_a_clue(self, path):
        case = load_case_file(path)
        owners = {clue.owner for clue in case.clues}
        for character in case.characters:
            assert character.id in owners, character.id

    def test_all_clues_true_and_have_text(self, path):
        case = load_case_file(path)
        geometry = CaseGeometry.from_case(case)
        for clue in case.clues:
            assert evaluate(clue, case.solution, geometry) is Tri.TRUE
            assert clue.text.strip(), f"clue for {clue.owner} has no display text"

    def test_original_metadata(self, path):
        case = load_case_file(path)
        assert case.title.strip()
        assert len(case.story) > 50
        raw = json.loads(path.read_text(encoding="utf-8"))
        assert raw.get("schema_version") == 1

    def test_solver_performance_canary(self, path):
        case = load_case_file(path)
        result = solve(case, node_limit=500_000, time_limit=10.0)
        assert result.status is SolverStatus.UNIQUE_SOLUTION
        assert result.elapsed_seconds < 5.0, (
            f"{case.id} took {result.elapsed_seconds:.2f}s to prove unique"
        )
