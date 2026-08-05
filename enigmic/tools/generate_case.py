"""Offline development utility that generates solver-validated cases.

Usage (from the repository root)::

    python -m enigmic.tools.generate_case --skeleton skeleton.json --seed 42 \
        --out case.json

A *skeleton* is a case JSON file without ``clues``, ``solution``, and
``killer_id`` - it defines the board (size, rooms, walls, blocked cells,
objects, features) and the cast (characters, victim).  The generator then:

1. Picks a random row/column permutation solution on walkable cells such
   that the victim shares a room with exactly one suspect (the murderer).
2. Builds a large pool of clues that are true in that solution.
3. Verifies the full pool yields a unique solution.
4. Greedily removes clues - easiest first - while uniqueness holds and
   every character keeps at least one clue.
5. Reports a rough difficulty score (solver nodes on the final clue set).
6. Runs the full validator before writing the case JSON.

WARNING: automatically generated cases are guaranteed to be *unique*, not
*fun*.  Always review generated cases manually before publishing them.

This tool is for cog developers; it is never exposed to Discord users.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Iterable

from enigmic.constants import IMPORT_NODE_LIMIT, IMPORT_TIME_LIMIT, ClueType, Role
from enigmic.constraints import CaseGeometry, Tri, evaluate
from enigmic.coordinates import Cell, format_coordinate, is_orthogonally_adjacent
from enigmic.models import Case, Character, Clue
from enigmic.solver import SolverStatus, solve
from enigmic.validator import validate_case

#: Clue families the minimizer must not eliminate entirely.  Without this the
#: greedy pass collapses every case onto whichever family survives longest
#: (in practice the plain directional clues), leaving rooms, objects, walls
#: and floor features as decoration that no clue ever references.
CLUE_FAMILIES: dict[str, frozenset[ClueType]] = {
    "room": frozenset({
        ClueType.IN_ROOM, ClueType.NOT_IN_ROOM,
        ClueType.SAME_ROOM_AS_CHARACTER, ClueType.DIFFERENT_ROOM_FROM_CHARACTER,
        ClueType.IN_SAME_ROOM_AS_OBJECT, ClueType.NOT_IN_SAME_ROOM_AS_OBJECT,
    }),
    # Adjacency is the only family walls can influence, so a case without one
    # of these renders a wall legend that affects nothing.
    # Only object adjacency is usable: two characters can never be beside
    # each other (see build_clue_pool), so walls can only ever influence a
    # character-to-object relationship.
    "adjacency": frozenset({
        ClueType.BESIDE_OBJECT, ClueType.NOT_BESIDE_OBJECT,
    }),
    "object": frozenset({
        ClueType.BESIDE_OBJECT, ClueType.NOT_BESIDE_OBJECT,
        ClueType.NORTH_OF_OBJECT, ClueType.SOUTH_OF_OBJECT,
        ClueType.EAST_OF_OBJECT, ClueType.WEST_OF_OBJECT,
        ClueType.IN_SAME_ROOM_AS_OBJECT, ClueType.NOT_IN_SAME_ROOM_AS_OBJECT,
    }),
    "compound": frozenset({
        ClueType.ALL_OF, ClueType.ANY_OF, ClueType.EXACTLY_ONE_OF,
    }),
    "feature": frozenset({ClueType.ON_FEATURE, ClueType.NOT_ON_FEATURE}),
}

#: Minimum number of *distinct* clue kinds each tier should retain.  Pure
#: minimisation drives this to one or two, which produces a valid but
#: monotonous puzzle.
MIN_DISTINCT_KINDS: dict[str, int] = {
    "beginner": 4,
    "easy": 5,
    "normal": 6,
    "hard": 7,
    "expert": 8,
}

#: Families each difficulty tier should exercise, when the solution admits
#: any true clue of that family at all.
REQUIRED_FAMILIES: dict[str, tuple[str, ...]] = {
    "beginner": ("room", "adjacency"),
    "easy": ("room", "adjacency", "object"),
    "normal": ("room", "adjacency", "object", "compound"),
    "hard": ("room", "adjacency", "object", "compound"),
    "expert": ("room", "adjacency", "object", "compound", "feature"),
}

#: Clue kinds ranked from most to least revealing.  During minimization the
#: most revealing clues are offered up for removal first, so the surviving
#: set leans on relational deduction instead of direct position giveaways.
_REMOVAL_PRIORITY: dict[ClueType, int] = {
    ClueType.IN_ROW: 0,
    ClueType.IN_COLUMN: 0,
    ClueType.ON_FEATURE: 1,
    ClueType.IN_ROOM: 2,
    ClueType.IN_SAME_ROOM_AS_OBJECT: 2,
    ClueType.BESIDE_OBJECT: 3,
    ClueType.BESIDE_CHARACTER: 3,
    ClueType.SAME_ROOM_AS_CHARACTER: 3,
    ClueType.DIRECTLY_NORTH_OF_CHARACTER: 4,
    ClueType.DIRECTLY_SOUTH_OF_CHARACTER: 4,
    ClueType.DIRECTLY_EAST_OF_CHARACTER: 4,
    ClueType.DIRECTLY_WEST_OF_CHARACTER: 4,
    ClueType.ANY_OF: 5,
    ClueType.EXACTLY_ONE_OF: 5,
    ClueType.ALL_OF: 5,
    ClueType.NORTH_OF_OBJECT: 6,
    ClueType.SOUTH_OF_OBJECT: 6,
    ClueType.EAST_OF_OBJECT: 6,
    ClueType.WEST_OF_OBJECT: 6,
    ClueType.NOT_IN_ROOM: 7,
    ClueType.NOT_ON_FEATURE: 7,
    ClueType.NOT_BESIDE_CHARACTER: 7,
    ClueType.NOT_BESIDE_OBJECT: 7,
    ClueType.NOT_IN_SAME_ROOM_AS_OBJECT: 7,
    ClueType.DIFFERENT_ROOM_FROM_CHARACTER: 7,
    ClueType.NORTH_OF_CHARACTER: 8,
    ClueType.SOUTH_OF_CHARACTER: 8,
    ClueType.EAST_OF_CHARACTER: 8,
    ClueType.WEST_OF_CHARACTER: 8,
    ClueType.NOT_IN_ROW: 9,
    ClueType.NOT_IN_COLUMN: 9,
}


# ---------------------------------------------------------------------------
# Solution generation
# ---------------------------------------------------------------------------


def generate_solution(
    skeleton: Case, rng: random.Random, *, max_tries: int = 5000
) -> tuple[dict[str, Cell], str]:
    """Pick a valid permutation solution and the murderer it implies.

    Returns ``(solution, killer_id)``.  Raises ``RuntimeError`` when the
    board admits no arrangement satisfying the murderer rule.
    """
    geometry = CaseGeometry.from_case(skeleton)
    size = skeleton.size
    suspects = [c.id for c in skeleton.characters if c.role is Role.SUSPECT]

    for _ in range(max_tries):
        columns = list(range(size))
        rng.shuffle(columns)
        cells = [(row, columns[row]) for row in range(size)]
        if any(cell not in geometry.walkable for cell in cells):
            continue
        by_room: dict[str, list[Cell]] = {}
        for cell in cells:
            room = geometry.room_of.get(cell)
            if room is None:
                break
            by_room.setdefault(room, []).append(cell)
        else:
            # The victim must stand in a room holding exactly two characters.
            candidate_rooms = [r for r, occupants in by_room.items() if len(occupants) == 2]
            if not candidate_rooms:
                continue
            room = rng.choice(candidate_rooms)
            victim_cell = rng.choice(by_room[room])
            killer_cell = next(c for c in by_room[room] if c != victim_cell)
            other_cells = [c for c in cells if c not in (victim_cell, killer_cell)]
            rng.shuffle(other_cells)
            killer_id = rng.choice(suspects)
            solution: dict[str, Cell] = {skeleton.victim_id: victim_cell, killer_id: killer_cell}
            remaining = [s for s in suspects if s != killer_id]
            for suspect_id, cell in zip(remaining, other_cells):
                solution[suspect_id] = cell
            return solution, killer_id
    raise RuntimeError(
        "Could not find a solution satisfying the murderer rule; check the "
        "room layout and blocked cells."
    )


# ---------------------------------------------------------------------------
# Clue pool generation
# ---------------------------------------------------------------------------


def _clean(name: str) -> str:
    return name.replace("_", " ")


def _clue_text(skeleton: Case, clue: Clue) -> str:
    """Produce readable English display text for a generated clue."""
    owner = skeleton.characters_by_id[clue.owner]
    verb = "was found" if owner.role is Role.VICTIM else "was"
    name = owner.short_name
    rooms = skeleton.rooms_by_id
    objects = skeleton.objects_by_id

    def other() -> str:
        return skeleton.characters_by_id[clue.params["character_id"]].short_name

    def room() -> str:
        return rooms[clue.params["room_id"]].name

    def obj() -> str:
        return objects[clue.params["object_id"]].name

    kind = clue.kind
    if kind is ClueType.IN_ROOM:
        return f"{name} {verb} in the {room()}."
    if kind is ClueType.NOT_IN_ROOM:
        return f"{name} {verb} not in the {room()}."
    if kind is ClueType.IN_ROW:
        return f"{name} {verb} in row {clue.params['row'] + 1}."
    if kind is ClueType.NOT_IN_ROW:
        return f"{name} {verb} not in row {clue.params['row'] + 1}."
    if kind is ClueType.IN_COLUMN:
        return f"{name} {verb} in column {'ABCDEFGH'[clue.params['column']]}."
    if kind is ClueType.NOT_IN_COLUMN:
        return f"{name} {verb} not in column {'ABCDEFGH'[clue.params['column']]}."
    if kind is ClueType.ON_FEATURE:
        return f"{name} {verb} standing on the {_clean(clue.params['feature'])}."
    if kind is ClueType.NOT_ON_FEATURE:
        return f"{name} {verb} not standing on the {_clean(clue.params['feature'])}."
    if kind is ClueType.BESIDE_CHARACTER:
        return f"{name} {verb} right beside {other()}."
    if kind is ClueType.NOT_BESIDE_CHARACTER:
        return f"{name} {verb} not beside {other()}."
    if kind is ClueType.NORTH_OF_CHARACTER:
        return f"{name} {verb} somewhere north of {other()}."
    if kind is ClueType.SOUTH_OF_CHARACTER:
        return f"{name} {verb} somewhere south of {other()}."
    if kind is ClueType.EAST_OF_CHARACTER:
        return f"{name} {verb} somewhere east of {other()}."
    if kind is ClueType.WEST_OF_CHARACTER:
        return f"{name} {verb} somewhere west of {other()}."
    if kind is ClueType.DIRECTLY_NORTH_OF_CHARACTER:
        return f"{name} {verb} directly north of {other()}."
    if kind is ClueType.DIRECTLY_SOUTH_OF_CHARACTER:
        return f"{name} {verb} directly south of {other()}."
    if kind is ClueType.DIRECTLY_EAST_OF_CHARACTER:
        return f"{name} {verb} directly east of {other()}."
    if kind is ClueType.DIRECTLY_WEST_OF_CHARACTER:
        return f"{name} {verb} directly west of {other()}."
    if kind is ClueType.SAME_ROOM_AS_CHARACTER:
        return f"{name} {verb} in the same room as {other()}."
    if kind is ClueType.DIFFERENT_ROOM_FROM_CHARACTER:
        return f"{name} {verb} not in the same room as {other()}."
    if kind is ClueType.BESIDE_OBJECT:
        return f"{name} {verb} right beside the {obj()}."
    if kind is ClueType.NOT_BESIDE_OBJECT:
        return f"{name} {verb} not beside the {obj()}."
    if kind is ClueType.NORTH_OF_OBJECT:
        return f"{name} {verb} somewhere north of the {obj()}."
    if kind is ClueType.SOUTH_OF_OBJECT:
        return f"{name} {verb} somewhere south of the {obj()}."
    if kind is ClueType.EAST_OF_OBJECT:
        return f"{name} {verb} somewhere east of the {obj()}."
    if kind is ClueType.WEST_OF_OBJECT:
        return f"{name} {verb} somewhere west of the {obj()}."
    if kind is ClueType.IN_SAME_ROOM_AS_OBJECT:
        return f"{name} {verb} in the same room as the {obj()}."
    if kind is ClueType.NOT_IN_SAME_ROOM_AS_OBJECT:
        return f"{name} {verb} not in the room with the {obj()}."
    if kind is ClueType.ANY_OF:
        rooms_named = [
            rooms[child.params["room_id"]].name
            for child in clue.children
            if child.kind is ClueType.IN_ROOM
        ]
        if len(rooms_named) == len(clue.children):
            joined = " or the ".join(rooms_named)
            return f"{name} {verb} either in the {joined}."
        return f"At least one of these is true about {name}: " + " / ".join(
            _clue_text(skeleton, child) for child in clue.children
        )
    if kind is ClueType.EXACTLY_ONE_OF:
        return f"Exactly one of these is true about {name}: " + " / ".join(
            _clue_text(skeleton, child) for child in clue.children
        )
    if kind is ClueType.ALL_OF:
        return f"All of these are true about {name}: " + " / ".join(
            _clue_text(skeleton, child) for child in clue.children
        )
    raise ValueError(f"No text template for clue type {kind}")


def _simple(owner: str, kind: ClueType, **params) -> Clue:
    return Clue(owner=owner, kind=kind, params=params, text="")


def build_clue_pool(
    skeleton: Case,
    solution: dict[str, Cell],
    geometry: CaseGeometry,
    rng: random.Random,
) -> list[Clue]:
    """Build a pool of candidate clues, all true in the solution."""
    pool: list[Clue] = []
    room_ids = [room.id for room in skeleton.rooms]
    char_ids = [c.id for c in skeleton.characters]

    for owner in char_ids:
        cell = solution[owner]
        room_id = geometry.room_of[cell]

        pool.append(_simple(owner, ClueType.IN_ROW, row=cell[0]))
        pool.append(_simple(owner, ClueType.IN_COLUMN, column=cell[1]))
        pool.append(_simple(owner, ClueType.IN_ROOM, room_id=room_id))
        for feature in geometry.features_of.get(cell, ()):
            pool.append(_simple(owner, ClueType.ON_FEATURE, feature=feature))

        wrong_rooms = [r for r in room_ids if r != room_id]
        for wrong in rng.sample(wrong_rooms, min(2, len(wrong_rooms))):
            pool.append(_simple(owner, ClueType.NOT_IN_ROOM, room_id=wrong))
            # "Either their true room or a wrong room" - a solid deduction clue.
            pool.append(
                Clue(
                    owner=owner,
                    kind=ClueType.ANY_OF,
                    params={},
                    text="",
                    children=(
                        _simple(owner, ClueType.IN_ROOM, room_id=room_id),
                        _simple(owner, ClueType.IN_ROOM, room_id=wrong),
                    ),
                )
            )

        for target in char_ids:
            if target == owner:
                continue
            target_cell = solution[target]
            # Two characters can never be orthogonally adjacent: adjacency
            # requires sharing a row or a column, and the puzzle allows
            # neither.  So beside_character is unsatisfiable and
            # not_beside_character is a tautology - emitting either would
            # give the player a clue that reads meaningfully but says
            # nothing.  Adjacency clues are therefore object-only.
            if cell[0] < target_cell[0]:
                pool.append(
                    _simple(owner, ClueType.NORTH_OF_CHARACTER, character_id=target)
                )
            if cell[0] > target_cell[0]:
                pool.append(
                    _simple(owner, ClueType.SOUTH_OF_CHARACTER, character_id=target)
                )
            if cell[1] > target_cell[1]:
                pool.append(
                    _simple(owner, ClueType.EAST_OF_CHARACTER, character_id=target)
                )
            if cell[1] < target_cell[1]:
                pool.append(
                    _simple(owner, ClueType.WEST_OF_CHARACTER, character_id=target)
                )
            # directly_* between two characters requires a shared column
            # (north/south) or row (east/west); both are forbidden, so these
            # conditions can never hold and are deliberately not emitted.
            if geometry.same_room(cell, target_cell):
                pool.append(
                    _simple(owner, ClueType.SAME_ROOM_AS_CHARACTER,
                            character_id=target)
                )
            elif rng.random() < 0.35:
                pool.append(
                    _simple(owner, ClueType.DIFFERENT_ROOM_FROM_CHARACTER,
                            character_id=target)
                )

        for game_object in skeleton.objects:
            object_cell = game_object.cell
            adjacent = is_orthogonally_adjacent(cell, object_cell)
            if geometry.beside(cell, object_cell):
                pool.append(
                    _simple(owner, ClueType.BESIDE_OBJECT, object_id=game_object.id)
                )
            elif adjacent:
                # Geometrically adjacent but wall-separated: this clue is
                # true only because of the wall, so it makes the wall
                # load-bearing rather than decorative.
                pool.append(
                    _simple(owner, ClueType.NOT_BESIDE_OBJECT,
                            object_id=game_object.id)
                )
            elif rng.random() < 0.3:
                pool.append(
                    _simple(owner, ClueType.NOT_BESIDE_OBJECT,
                            object_id=game_object.id)
                )
            if cell[0] < object_cell[0] and rng.random() < 0.5:
                pool.append(
                    _simple(owner, ClueType.NORTH_OF_OBJECT, object_id=game_object.id)
                )
            if cell[0] > object_cell[0] and rng.random() < 0.5:
                pool.append(
                    _simple(owner, ClueType.SOUTH_OF_OBJECT, object_id=game_object.id)
                )
            if cell[1] > object_cell[1] and rng.random() < 0.5:
                pool.append(
                    _simple(owner, ClueType.EAST_OF_OBJECT, object_id=game_object.id)
                )
            if cell[1] < object_cell[1] and rng.random() < 0.5:
                pool.append(
                    _simple(owner, ClueType.WEST_OF_OBJECT, object_id=game_object.id)
                )
            if geometry.same_room(cell, object_cell):
                pool.append(
                    _simple(owner, ClueType.IN_SAME_ROOM_AS_OBJECT,
                            object_id=game_object.id)
                )

    # Sanity: every pooled clue must be true in the solution.
    verified = []
    for clue in pool:
        if evaluate(clue, solution, geometry) is Tri.TRUE:
            verified.append(clue)
    return verified


# ---------------------------------------------------------------------------
# Minimization
# ---------------------------------------------------------------------------


def _with_clues(skeleton: Case, clues: list[Clue], solution: dict[str, Cell],
                killer_id: str) -> Case:
    from dataclasses import replace

    return replace(
        skeleton,
        clues=tuple(clues),
        solution=dict(solution),
        killer_id=killer_id,
    )


def _family_counts(clues: Iterable[Clue]) -> dict[str, int]:
    counts = {name: 0 for name in CLUE_FAMILIES}
    for clue in clues:
        for name, kinds in CLUE_FAMILIES.items():
            if clue.kind in kinds:
                counts[name] += 1
    return counts


def minimize_clues(
    skeleton: Case,
    solution: dict[str, Cell],
    killer_id: str,
    pool: list[Clue],
    geometry: CaseGeometry,
    rng: random.Random,
    *,
    passes: int = 2,
    required_families: Iterable[str] = (),
    keep_ids: frozenset[int] = frozenset(),
    min_distinct_kinds: int = 0,
) -> list[Clue]:
    """Greedily drop clues while the puzzle stays unique.

    The most revealing clues are dropped first.  A clue is kept when removing
    it would break uniqueness, strand its owner without any clue, or empty a
    required clue family (so every tier keeps a mix of deduction kinds rather
    than collapsing onto one).
    """
    clues = list(pool)
    # Only demand families the solution can actually supply a true clue for.
    available = _family_counts(pool)
    protected = tuple(
        name for name in required_families if available.get(name, 0) > 0
    )
    # keep_ids marks clues whose truth depends on the declared walls; keeping
    # at least one stops minimisation from reducing the walls to decoration.
    want_wall_clue = any(id(c) in keep_ids for c in pool)

    # Choose up front which clue kinds this case will keep.  A pure count
    # floor is not enough: removal priority is fixed, so the same handful of
    # kinds would survive in every case and the whole bundle would read the
    # same.  Sampling the protected kinds per case spreads the variety.
    available_kinds = {c.kind for c in pool}
    plain_directional = {
        ClueType.NORTH_OF_CHARACTER, ClueType.SOUTH_OF_CHARACTER,
        ClueType.EAST_OF_CHARACTER, ClueType.WEST_OF_CHARACTER,
    }
    distinctive = sorted(
        (k for k in available_kinds if k not in plain_directional),
        key=lambda k: k.value,
    )
    wanted_kinds = set(
        rng.sample(distinctive, min(len(distinctive), max(0, min_distinct_kinds - 2)))
    )
    for _ in range(passes):
        order = sorted(
            range(len(clues)),
            key=lambda i: (_REMOVAL_PRIORITY.get(clues[i].kind, 5), rng.random()),
        )
        removed_any = False
        for index in order:
            clue = clues[index]
            if clue is None:
                continue
            candidate = [c for i, c in enumerate(clues) if c is not None and i != index]
            owners = {c.owner for c in candidate}
            if clue.owner not in owners:
                continue  # every character must keep at least one clue
            remaining = _family_counts(candidate)
            if any(remaining[name] == 0 for name in protected):
                continue  # keep at least one clue of every required family
            if want_wall_clue and not any(id(c) in keep_ids for c in candidate):
                continue  # keep at least one wall-dependent clue
            kinds = {c.kind for c in candidate}
            if clue.kind in wanted_kinds and clue.kind not in kinds:
                continue  # keep at least one clue of each protected kind
            if min_distinct_kinds and len(kinds) < min(
                min_distinct_kinds, len(available_kinds)
            ):
                continue  # keep the puzzle's clue kinds varied
            case = _with_clues(skeleton, candidate, solution, killer_id)
            # Solve under the strict import budget so every clue set we keep
            # is guaranteed to re-validate within that budget later.
            result = solve(
                case,
                geometry=geometry,
                max_solutions=2,
                node_limit=IMPORT_NODE_LIMIT // 2,
                time_limit=IMPORT_TIME_LIMIT / 2,
            )
            if result.status is SolverStatus.UNIQUE_SOLUTION:
                clues[index] = None  # type: ignore[call-overload]
                removed_any = True
        clues = [c for c in clues if c is not None]
        if not removed_any:
            break
    return clues


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def generate_case(
    skeleton: Case,
    *,
    seed: int,
    passes: int = 2,
) -> tuple[Case, dict]:
    """Generate a complete validated case from a skeleton.

    Returns ``(case, stats)`` where stats includes the difficulty proxy
    (solver nodes on the final clue set).  Raises ``RuntimeError`` when
    generation or validation fails.
    """
    rng = random.Random(seed)
    geometry = CaseGeometry.from_case(skeleton)
    solution, killer_id = generate_solution(skeleton, rng)

    pool = build_clue_pool(skeleton, solution, geometry, rng)
    full_case = _with_clues(skeleton, pool, solution, killer_id)
    full_result = solve(
        full_case,
        geometry=geometry,
        max_solutions=2,
        node_limit=IMPORT_NODE_LIMIT,
        time_limit=IMPORT_TIME_LIMIT,
    )
    if full_result.status is not SolverStatus.UNIQUE_SOLUTION:
        raise RuntimeError(
            f"The full clue pool does not pin a unique solution "
            f"(status: {full_result.status.value}); seed {seed} is unusable."
        )

    # A clue is wall-dependent when removing the walls changes its truth.
    from dataclasses import replace as _replace

    geometry_no_walls = CaseGeometry.from_case(_replace(skeleton, walls=frozenset()))
    wall_ids = frozenset(
        id(clue)
        for clue in pool
        if evaluate(clue, solution, geometry)
        is not evaluate(clue, solution, geometry_no_walls)
    )

    clues = minimize_clues(
        skeleton, solution, killer_id, pool, geometry, rng, passes=passes,
        required_families=REQUIRED_FAMILIES.get(skeleton.difficulty.value, ()),
        keep_ids=wall_ids,
        min_distinct_kinds=MIN_DISTINCT_KINDS.get(skeleton.difficulty.value, 0),
    )
    # Attach display text now that the final set is known.
    clues = [
        Clue(owner=c.owner, kind=c.kind, params=c.params,
             text=_clue_text(skeleton, c), children=c.children)
        for c in clues
    ]
    case = _with_clues(skeleton, clues, solution, killer_id)

    report = validate_case(case)
    if not report.ok:
        raise RuntimeError("Generated case failed validation:\n" + report.render())

    final_result = report.solver_result
    stats = {
        "seed": seed,
        "clue_count": len(clues),
        "pool_size": len(pool),
        "difficulty_nodes": final_result.nodes_visited if final_result else 0,
        "solutions": final_result.solutions_found if final_result else 0,
    }
    return case, stats


def _load_skeleton(path: Path) -> Case:
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("clues", [])
    data.setdefault("solution", {})
    data.setdefault("killer_id", "")
    return Case.from_dict(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a solver-validated Enigmic case from a skeleton."
    )
    parser.add_argument("--skeleton", required=True, type=Path,
                        help="Skeleton JSON (case without clues/solution/killer).")
    parser.add_argument("--seed", required=True, type=int,
                        help="Deterministic random seed.")
    parser.add_argument("--out", required=True, type=Path,
                        help="Output path for the generated case JSON.")
    parser.add_argument("--passes", type=int, default=2,
                        help="Minimization passes (default 2).")
    args = parser.parse_args(argv)

    skeleton = _load_skeleton(args.skeleton)
    case, stats = generate_case(skeleton, seed=args.seed, passes=args.passes)

    args.out.write_text(
        json.dumps(case.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {args.out}")
    print(
        f"seed={stats['seed']} clues={stats['clue_count']} "
        f"(pool {stats['pool_size']}) difficulty_nodes={stats['difficulty_nodes']}"
    )
    print(
        "WARNING: generated cases are unique but not necessarily fun - "
        "review the clue list manually before publishing."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
