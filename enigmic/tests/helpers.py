"""Shared fixtures for the Enigmic test suite.

Provides a small hand-built 4x4 case used across constraint, solver, and
validator tests:

* Rooms: "hall" (columns A-B) and "study" (columns C-D).
* Blocked cell: D4 (3, 3).
* Objects: a non-blocking "statue" at D1 (0, 3) and a blocking "cabinet"
  at A4 (3, 0) - so A4 is blocked through the object as well.
* Feature: a "red_rug" on C3 (2, 2) and A1 (0, 0).
* Characters: suspects Alma (A), Bruno (B), Cora (C) and victim Vera (V).
* Solution: Alma A1 (0,0), Bruno C2 (1,2), Vera D3 (2,3), Cora B4 (3,1).
  Vera is in the study with only Bruno, so Bruno is the murderer.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from enigmic.constants import ClueType, Difficulty, Role
from enigmic.coordinates import Cell
from enigmic.models import Case, Character, Clue, GameObject, Room

DEFAULT_SOLUTION: dict[str, Cell] = {
    "suspect_alma": (0, 0),
    "suspect_bruno": (1, 2),
    "victim_vera": (2, 3),
    "suspect_cora": (3, 1),
}


def make_clue(owner: str, kind: ClueType, text: str = "", **params: Any) -> Clue:
    """Build a simple (non-compound) clue for tests."""
    return Clue(owner=owner, kind=kind, params=params, text=text)


def make_compound(owner: str, kind: ClueType, children: Iterable[Clue], text: str = "") -> Clue:
    """Build a compound clue for tests."""
    return Clue(owner=owner, kind=kind, params={}, text=text, children=tuple(children))


def default_clues() -> tuple[Clue, ...]:
    """One true clue per character for the default solution."""
    return (
        make_clue("suspect_alma", ClueType.IN_ROOM, room_id="hall"),
        make_clue("suspect_bruno", ClueType.IN_ROOM, room_id="study"),
        make_clue("suspect_cora", ClueType.IN_ROW, row=3),
        make_clue("victim_vera", ClueType.IN_ROOM, room_id="study"),
    )


def unique_clues() -> tuple[Clue, ...]:
    """A clue set that (with the murderer rule) forces the default solution.

    Deduction: Cora must be at B4 - C4 would put a second suspect in the
    study with Vera.  Alma is in the hall on row 1 and column B is taken,
    so she is at A1.  Vera is in the study in column D south of Bruno,
    leaving D3 for Vera and C2 for Bruno.
    """
    return (
        make_compound("suspect_alma", ClueType.ALL_OF, [
            make_clue("suspect_alma", ClueType.IN_ROOM, room_id="hall"),
            make_clue("suspect_alma", ClueType.IN_ROW, row=0),
        ], text="Alma was in the Hall, in the first row."),
        make_clue("suspect_bruno", ClueType.IN_ROOM, room_id="study"),
        make_clue("suspect_cora", ClueType.IN_ROW, row=3),
        make_clue("victim_vera", ClueType.IN_ROOM, room_id="study"),
        make_clue("victim_vera", ClueType.SOUTH_OF_CHARACTER,
                  character_id="suspect_bruno"),
        make_clue("victim_vera", ClueType.IN_COLUMN, column=3),
    )


def make_test_case(
    *,
    walls: Iterable[tuple[Cell, Cell]] = (),
    clues: Iterable[Clue] | None = None,
    solution: Mapping[str, Cell] | None = None,
    blocked_cells: Iterable[Cell] = ((3, 3),),
    killer_id: str = "suspect_bruno",
    victim_id: str = "victim_vera",
    characters: Iterable[Character] | None = None,
    rooms: Iterable[Room] | None = None,
    case_id: str = "test_case",
) -> Case:
    """Build the standard 4x4 test case, optionally overriding pieces."""
    if rooms is None:
        rooms = (
            Room(
                id="hall",
                name="Hall",
                cells=frozenset((r, c) for r in range(4) for c in (0, 1)),
                render_label_cell=(0, 0),
            ),
            Room(
                id="study",
                name="Study",
                cells=frozenset((r, c) for r in range(4) for c in (2, 3)),
                render_label_cell=(0, 2),
            ),
        )
    if characters is None:
        characters = (
            Character(id="suspect_alma", name="Alma Reed", short_name="Alma",
                      role=Role.SUSPECT, symbol="A"),
            Character(id="suspect_bruno", name="Bruno Falk", short_name="Bruno",
                      role=Role.SUSPECT, symbol="B"),
            Character(id="suspect_cora", name="Cora Lind", short_name="Cora",
                      role=Role.SUSPECT, symbol="C"),
            Character(id="victim_vera", name="Vera Moss", short_name="Vera",
                      role=Role.VICTIM, symbol="V"),
        )
    return Case(
        schema_version=1,
        id=case_id,
        title="Test Case",
        difficulty=Difficulty.BEGINNER,
        story="A test story.",
        size=4,
        rooms=tuple(rooms),
        blocked_cells=frozenset(blocked_cells),
        cell_features={(2, 2): ("red_rug",), (0, 0): ("red_rug",)},
        objects=(
            GameObject(id="statue", name="bronze statue", cell=(0, 3),
                       blocks_movement=False, symbol="ST"),
            GameObject(id="cabinet", name="oak cabinet", cell=(3, 0),
                       blocks_movement=True, symbol="CB"),
        ),
        walls=frozenset(
            tuple(sorted(pair)) for pair in walls  # type: ignore[arg-type]
        ),
        characters=tuple(characters),
        victim_id=victim_id,
        clues=tuple(clues if clues is not None else default_clues()),
        solution=dict(solution if solution is not None else DEFAULT_SOLUTION),
        killer_id=killer_id,
    )
