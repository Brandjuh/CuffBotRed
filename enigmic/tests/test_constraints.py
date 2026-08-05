"""Tests for the three-valued constraint engine and case geometry."""

import pytest

from enigmic.constants import ClueType
from enigmic.constraints import CaseGeometry, Tri, clues_touching, evaluate, tri_not
from enigmic.errors import CaseValidationError
from enigmic.models import Clue

from .helpers import make_clue, make_compound, make_test_case


@pytest.fixture()
def case():
    return make_test_case()


@pytest.fixture()
def geo(case):
    return CaseGeometry.from_case(case)


class TestTri:
    def test_tri_not(self):
        assert tri_not(Tri.TRUE) is Tri.FALSE
        assert tri_not(Tri.FALSE) is Tri.TRUE
        assert tri_not(Tri.UNKNOWN) is Tri.UNKNOWN


class TestGeometry:
    def test_walkable_excludes_blocked_and_blocking_objects(self, geo):
        assert (3, 3) not in geo.walkable  # blocked cell
        assert (3, 0) not in geo.walkable  # blocking cabinet
        assert (0, 3) in geo.walkable  # non-blocking statue

    def test_room_lookup(self, geo):
        assert geo.room_of[(0, 0)] == "hall"
        assert geo.room_of[(2, 3)] == "study"
        assert geo.same_room((0, 0), (3, 1))
        assert not geo.same_room((0, 1), (0, 2))

    def test_adjacency_without_walls(self, geo):
        assert geo.beside((1, 1), (1, 2))
        assert geo.beside((1, 1), (0, 1))
        assert not geo.beside((1, 1), (2, 2))  # diagonal
        assert not geo.beside((1, 1), (1, 3))  # distance two

    def test_wall_blocks_beside_both_directions(self):
        case = make_test_case(walls=[((1, 1), (1, 2))])
        geo = CaseGeometry.from_case(case)
        assert not geo.beside((1, 1), (1, 2))
        assert not geo.beside((1, 2), (1, 1))
        # Other edges of the same cells are unaffected.
        assert geo.beside((1, 1), (0, 1))
        assert geo.beside((1, 2), (1, 3))

    def test_wall_normalization_order_independent(self):
        case_a = make_test_case(walls=[((1, 1), (1, 2))])
        case_b = make_test_case(walls=[((1, 2), (1, 1))])
        assert case_a.walls == case_b.walls

    def test_board_edge_has_fewer_neighbors(self, geo):
        assert geo.adjacency[(0, 0)] == frozenset({(0, 1), (1, 0)})

    def test_feature_lookup(self, geo):
        assert geo.cells_with_feature("red_rug") == frozenset({(2, 2), (0, 0)})


class TestPositionClues:
    def test_in_room(self, geo):
        clue = make_clue("suspect_alma", ClueType.IN_ROOM, room_id="hall")
        assert evaluate(clue, {"suspect_alma": (0, 0)}, geo) is Tri.TRUE
        assert evaluate(clue, {"suspect_alma": (0, 2)}, geo) is Tri.FALSE
        assert evaluate(clue, {}, geo) is Tri.UNKNOWN

    def test_not_in_room(self, geo):
        clue = make_clue("suspect_alma", ClueType.NOT_IN_ROOM, room_id="hall")
        assert evaluate(clue, {"suspect_alma": (0, 2)}, geo) is Tri.TRUE
        assert evaluate(clue, {"suspect_alma": (0, 0)}, geo) is Tri.FALSE
        assert evaluate(clue, {}, geo) is Tri.UNKNOWN

    def test_in_row_and_column(self, geo):
        row_clue = make_clue("suspect_alma", ClueType.IN_ROW, row=2)
        col_clue = make_clue("suspect_alma", ClueType.IN_COLUMN, column=1)
        assert evaluate(row_clue, {"suspect_alma": (2, 0)}, geo) is Tri.TRUE
        assert evaluate(row_clue, {"suspect_alma": (1, 0)}, geo) is Tri.FALSE
        assert evaluate(col_clue, {"suspect_alma": (0, 1)}, geo) is Tri.TRUE
        assert evaluate(col_clue, {"suspect_alma": (0, 2)}, geo) is Tri.FALSE

    def test_not_in_row_and_column(self, geo):
        row_clue = make_clue("suspect_alma", ClueType.NOT_IN_ROW, row=2)
        col_clue = make_clue("suspect_alma", ClueType.NOT_IN_COLUMN, column=1)
        assert evaluate(row_clue, {"suspect_alma": (1, 0)}, geo) is Tri.TRUE
        assert evaluate(row_clue, {"suspect_alma": (2, 0)}, geo) is Tri.FALSE
        # Both polarities matter: an inverted evaluator must fail here.
        assert evaluate(col_clue, {"suspect_alma": (0, 0)}, geo) is Tri.TRUE
        assert evaluate(col_clue, {"suspect_alma": (0, 1)}, geo) is Tri.FALSE
        assert evaluate(col_clue, {}, geo) is Tri.UNKNOWN

    def test_features(self, geo):
        on = make_clue("suspect_alma", ClueType.ON_FEATURE, feature="red_rug")
        off = make_clue("suspect_alma", ClueType.NOT_ON_FEATURE, feature="red_rug")
        assert evaluate(on, {"suspect_alma": (2, 2)}, geo) is Tri.TRUE
        assert evaluate(on, {"suspect_alma": (1, 1)}, geo) is Tri.FALSE
        assert evaluate(off, {"suspect_alma": (1, 1)}, geo) is Tri.TRUE
        assert evaluate(off, {"suspect_alma": (2, 2)}, geo) is Tri.FALSE
        assert evaluate(on, {}, geo) is Tri.UNKNOWN
        assert evaluate(off, {}, geo) is Tri.UNKNOWN


class TestCharacterRelationClues:
    def test_beside_character(self, geo):
        clue = make_clue("suspect_alma", ClueType.BESIDE_CHARACTER,
                         character_id="suspect_bruno")
        both = {"suspect_alma": (1, 1), "suspect_bruno": (1, 2)}
        assert evaluate(clue, both, geo) is Tri.TRUE
        diagonal = {"suspect_alma": (1, 1), "suspect_bruno": (2, 2)}
        assert evaluate(clue, diagonal, geo) is Tri.FALSE

    def test_beside_character_blocked_by_wall(self):
        case = make_test_case(walls=[((1, 1), (1, 2))])
        geo = CaseGeometry.from_case(case)
        clue = make_clue("suspect_alma", ClueType.BESIDE_CHARACTER,
                         character_id="suspect_bruno")
        both = {"suspect_alma": (1, 1), "suspect_bruno": (1, 2)}
        assert evaluate(clue, both, geo) is Tri.FALSE

    def test_partial_assignment_is_unknown(self, geo):
        clue = make_clue("suspect_alma", ClueType.BESIDE_CHARACTER,
                         character_id="suspect_bruno")
        assert evaluate(clue, {"suspect_alma": (1, 1)}, geo) is Tri.UNKNOWN
        assert evaluate(clue, {"suspect_bruno": (1, 2)}, geo) is Tri.UNKNOWN
        assert evaluate(clue, {}, geo) is Tri.UNKNOWN

    def test_not_beside_character(self, geo):
        clue = make_clue("suspect_alma", ClueType.NOT_BESIDE_CHARACTER,
                         character_id="suspect_bruno")
        apart = {"suspect_alma": (0, 0), "suspect_bruno": (3, 2)}
        assert evaluate(clue, apart, geo) is Tri.TRUE
        together = {"suspect_alma": (1, 1), "suspect_bruno": (1, 2)}
        assert evaluate(clue, together, geo) is Tri.FALSE

    def test_directional_character_clues(self, geo):
        # Alma at (0, 3): north of Bruno at (2, 1) and east of him.
        assignment = {"suspect_alma": (0, 3), "suspect_bruno": (2, 1)}
        north = make_clue("suspect_alma", ClueType.NORTH_OF_CHARACTER,
                          character_id="suspect_bruno")
        south = make_clue("suspect_alma", ClueType.SOUTH_OF_CHARACTER,
                          character_id="suspect_bruno")
        east = make_clue("suspect_alma", ClueType.EAST_OF_CHARACTER,
                         character_id="suspect_bruno")
        west = make_clue("suspect_alma", ClueType.WEST_OF_CHARACTER,
                         character_id="suspect_bruno")
        assert evaluate(north, assignment, geo) is Tri.TRUE
        assert evaluate(south, assignment, geo) is Tri.FALSE
        assert evaluate(east, assignment, geo) is Tri.TRUE
        assert evaluate(west, assignment, geo) is Tri.FALSE

    def test_directional_ignores_walls(self):
        case = make_test_case(walls=[((0, 1), (1, 1))])
        geo = CaseGeometry.from_case(case)
        clue = make_clue("suspect_alma", ClueType.NORTH_OF_CHARACTER,
                         character_id="suspect_bruno")
        assignment = {"suspect_alma": (0, 1), "suspect_bruno": (1, 1)}
        assert evaluate(clue, assignment, geo) is Tri.TRUE

    def test_directly_directional_character_clues(self, geo):
        aligned = {"suspect_alma": (0, 2), "suspect_bruno": (3, 2)}
        directly_north = make_clue("suspect_alma",
                                   ClueType.DIRECTLY_NORTH_OF_CHARACTER,
                                   character_id="suspect_bruno")
        assert evaluate(directly_north, aligned, geo) is Tri.TRUE
        offset = {"suspect_alma": (0, 1), "suspect_bruno": (3, 2)}
        assert evaluate(directly_north, offset, geo) is Tri.FALSE
        directly_south = make_clue("suspect_bruno",
                                   ClueType.DIRECTLY_SOUTH_OF_CHARACTER,
                                   character_id="suspect_alma")
        assert evaluate(directly_south, aligned, geo) is Tri.TRUE
        row_aligned = {"suspect_alma": (2, 0), "suspect_bruno": (2, 3)}
        directly_east = make_clue("suspect_bruno",
                                  ClueType.DIRECTLY_EAST_OF_CHARACTER,
                                  character_id="suspect_alma")
        directly_west = make_clue("suspect_alma",
                                  ClueType.DIRECTLY_WEST_OF_CHARACTER,
                                  character_id="suspect_bruno")
        assert evaluate(directly_east, row_aligned, geo) is Tri.TRUE
        assert evaluate(directly_west, row_aligned, geo) is Tri.TRUE

        # Off-row/off-column pairs must be FALSE, not merely "not TRUE":
        # without this an evaluator weakened to the non-strict direction
        # (e.g. any westward cell) would still pass.
        offset_pair = {"suspect_alma": (2, 0), "suspect_bruno": (3, 3)}
        assert evaluate(directly_east, offset_pair, geo) is Tri.FALSE
        assert evaluate(directly_west, offset_pair, geo) is Tri.FALSE
        assert evaluate(directly_south, offset_pair, geo) is Tri.FALSE

    def test_same_and_different_room(self, geo):
        same = make_clue("suspect_alma", ClueType.SAME_ROOM_AS_CHARACTER,
                         character_id="suspect_bruno")
        different = make_clue("suspect_alma", ClueType.DIFFERENT_ROOM_FROM_CHARACTER,
                              character_id="suspect_bruno")
        hall_pair = {"suspect_alma": (0, 0), "suspect_bruno": (2, 1)}
        split_pair = {"suspect_alma": (0, 0), "suspect_bruno": (2, 2)}
        assert evaluate(same, hall_pair, geo) is Tri.TRUE
        assert evaluate(same, split_pair, geo) is Tri.FALSE
        assert evaluate(different, split_pair, geo) is Tri.TRUE
        assert evaluate(different, hall_pair, geo) is Tri.FALSE


class TestObjectClues:
    # The statue sits at D1 = (0, 3); the cabinet at A4 = (3, 0).

    def test_beside_object(self, geo):
        clue = make_clue("suspect_alma", ClueType.BESIDE_OBJECT, object_id="statue")
        assert evaluate(clue, {"suspect_alma": (0, 2)}, geo) is Tri.TRUE
        assert evaluate(clue, {"suspect_alma": (1, 2)}, geo) is Tri.FALSE  # diagonal
        assert evaluate(clue, {}, geo) is Tri.UNKNOWN

    def test_beside_blocking_object_from_walkable_cell(self, geo):
        clue = make_clue("suspect_alma", ClueType.BESIDE_OBJECT, object_id="cabinet")
        assert evaluate(clue, {"suspect_alma": (2, 0)}, geo) is Tri.TRUE

    def test_not_beside_object(self, geo):
        clue = make_clue("suspect_alma", ClueType.NOT_BESIDE_OBJECT, object_id="statue")
        assert evaluate(clue, {"suspect_alma": (3, 2)}, geo) is Tri.TRUE
        assert evaluate(clue, {"suspect_alma": (1, 3)}, geo) is Tri.FALSE

    def test_directional_object_clues(self, geo):
        south = make_clue("suspect_alma", ClueType.SOUTH_OF_OBJECT, object_id="statue")
        west = make_clue("suspect_alma", ClueType.WEST_OF_OBJECT, object_id="statue")
        north = make_clue("suspect_alma", ClueType.NORTH_OF_OBJECT, object_id="cabinet")
        east = make_clue("suspect_alma", ClueType.EAST_OF_OBJECT, object_id="cabinet")
        assignment = {"suspect_alma": (2, 1)}
        assert evaluate(south, assignment, geo) is Tri.TRUE
        assert evaluate(west, assignment, geo) is Tri.TRUE
        assert evaluate(north, assignment, geo) is Tri.TRUE
        assert evaluate(east, assignment, geo) is Tri.TRUE
        assert evaluate(south, {"suspect_alma": (0, 0)}, geo) is Tri.FALSE
        # The opposite corner falsifies each direction in turn.
        assert evaluate(north, {"suspect_alma": (3, 1)}, geo) is Tri.FALSE
        assert evaluate(east, {"suspect_alma": (2, 0)}, geo) is Tri.FALSE
        assert evaluate(west, {"suspect_alma": (0, 3)}, geo) is Tri.FALSE

    def test_same_room_as_object(self, geo):
        in_room = make_clue("suspect_alma", ClueType.IN_SAME_ROOM_AS_OBJECT,
                            object_id="statue")
        not_in_room = make_clue("suspect_alma", ClueType.NOT_IN_SAME_ROOM_AS_OBJECT,
                                object_id="statue")
        assert evaluate(in_room, {"suspect_alma": (3, 2)}, geo) is Tri.TRUE
        assert evaluate(in_room, {"suspect_alma": (0, 0)}, geo) is Tri.FALSE
        assert evaluate(not_in_room, {"suspect_alma": (0, 0)}, geo) is Tri.TRUE
        assert evaluate(not_in_room, {"suspect_alma": (3, 2)}, geo) is Tri.FALSE
        assert evaluate(not_in_room, {}, geo) is Tri.UNKNOWN


class TestCompoundClues:
    def _in_room(self, room):
        return make_clue("suspect_alma", ClueType.IN_ROOM, room_id=room)

    def test_all_of(self, geo):
        clue = make_compound("suspect_alma", ClueType.ALL_OF, [
            self._in_room("hall"),
            make_clue("suspect_alma", ClueType.IN_ROW, row=0),
        ])
        assert evaluate(clue, {"suspect_alma": (0, 0)}, geo) is Tri.TRUE
        assert evaluate(clue, {"suspect_alma": (1, 0)}, geo) is Tri.FALSE
        assert evaluate(clue, {}, geo) is Tri.UNKNOWN

    def test_all_of_false_child_wins_over_unknown(self, geo):
        clue = make_compound("suspect_alma", ClueType.ALL_OF, [
            self._in_room("study"),
            make_clue("suspect_alma", ClueType.BESIDE_CHARACTER,
                      character_id="suspect_bruno"),
        ])
        # Alma in the hall makes the first child FALSE; the second is UNKNOWN.
        assert evaluate(clue, {"suspect_alma": (0, 0)}, geo) is Tri.FALSE

    def test_any_of(self, geo):
        clue = make_compound("suspect_alma", ClueType.ANY_OF, [
            self._in_room("study"),
            self._in_room("hall"),
        ])
        assert evaluate(clue, {"suspect_alma": (0, 0)}, geo) is Tri.TRUE
        assert evaluate(clue, {}, geo) is Tri.UNKNOWN

    def test_any_of_all_false(self, geo):
        clue = make_compound("suspect_alma", ClueType.ANY_OF, [
            make_clue("suspect_alma", ClueType.IN_ROW, row=0),
            make_clue("suspect_alma", ClueType.IN_ROW, row=1),
        ])
        assert evaluate(clue, {"suspect_alma": (2, 0)}, geo) is Tri.FALSE

    def test_any_of_true_child_wins_over_unknown(self, geo):
        clue = make_compound("suspect_alma", ClueType.ANY_OF, [
            self._in_room("hall"),
            make_clue("suspect_alma", ClueType.BESIDE_CHARACTER,
                      character_id="suspect_bruno"),
        ])
        assert evaluate(clue, {"suspect_alma": (0, 0)}, geo) is Tri.TRUE

    def test_exactly_one_of_true(self, geo):
        clue = make_compound("suspect_alma", ClueType.EXACTLY_ONE_OF, [
            make_clue("suspect_alma", ClueType.IN_ROW, row=0),
            make_clue("suspect_alma", ClueType.IN_COLUMN, column=1),
        ])
        assert evaluate(clue, {"suspect_alma": (0, 0)}, geo) is Tri.TRUE

    def test_exactly_one_of_two_true_is_false(self, geo):
        clue = make_compound("suspect_alma", ClueType.EXACTLY_ONE_OF, [
            make_clue("suspect_alma", ClueType.IN_ROW, row=0),
            make_clue("suspect_alma", ClueType.IN_COLUMN, column=0),
        ])
        assert evaluate(clue, {"suspect_alma": (0, 0)}, geo) is Tri.FALSE

    def test_exactly_one_of_zero_true_is_false(self, geo):
        clue = make_compound("suspect_alma", ClueType.EXACTLY_ONE_OF, [
            make_clue("suspect_alma", ClueType.IN_ROW, row=0),
            make_clue("suspect_alma", ClueType.IN_ROW, row=1),
        ])
        assert evaluate(clue, {"suspect_alma": (2, 2)}, geo) is Tri.FALSE

    def test_exactly_one_of_early_false_on_two_true(self, geo):
        # Two TRUE children make the clue FALSE even while another child
        # is still UNKNOWN.
        clue = make_compound("suspect_alma", ClueType.EXACTLY_ONE_OF, [
            make_clue("suspect_alma", ClueType.IN_ROW, row=0),
            make_clue("suspect_alma", ClueType.IN_COLUMN, column=0),
            make_clue("suspect_alma", ClueType.BESIDE_CHARACTER,
                      character_id="suspect_bruno"),
        ])
        assert evaluate(clue, {"suspect_alma": (0, 0)}, geo) is Tri.FALSE

    def test_exactly_one_of_unknown_cases(self, geo):
        beside = make_clue("suspect_alma", ClueType.BESIDE_CHARACTER,
                           character_id="suspect_bruno")
        one_true_one_unknown = make_compound(
            "suspect_alma", ClueType.EXACTLY_ONE_OF,
            [make_clue("suspect_alma", ClueType.IN_ROW, row=0), beside],
        )
        assert evaluate(one_true_one_unknown, {"suspect_alma": (0, 0)}, geo) is Tri.UNKNOWN
        zero_true_one_unknown = make_compound(
            "suspect_alma", ClueType.EXACTLY_ONE_OF,
            [make_clue("suspect_alma", ClueType.IN_ROW, row=1), beside],
        )
        assert evaluate(zero_true_one_unknown, {"suspect_alma": (0, 0)}, geo) is Tri.UNKNOWN


class TestClueParsing:
    def test_round_trip_simple(self):
        data = {
            "owner": "suspect_alma",
            "type": "in_room",
            "room_id": "hall",
            "text": "Alma was seen in the Hall.",
        }
        clue = Clue.from_dict(data, 4)
        assert clue.kind is ClueType.IN_ROOM
        assert clue.params["room_id"] == "hall"
        assert clue.to_dict() == data

    def test_row_and_column_normalization(self):
        row_clue = Clue.from_dict(
            {"owner": "x", "type": "in_row", "row": 3, "text": ""}, 4
        )
        assert row_clue.params["row"] == 2  # stored 0-based
        assert row_clue.to_dict()["row"] == 3
        col_clue = Clue.from_dict(
            {"owner": "x", "type": "in_column", "column": "B", "text": ""}, 4
        )
        assert col_clue.params["column"] == 1
        assert col_clue.to_dict()["column"] == "B"

    def test_compound_parsing(self):
        data = {
            "owner": "suspect_basil",
            "type": "any_of",
            "constraints": [
                {"type": "in_room", "room_id": "study"},
                {"type": "in_room", "room_id": "gallery"},
            ],
            "text": "Basil was either in the Study or the Gallery.",
        }
        clue = Clue.from_dict(data, 6)
        assert clue.kind is ClueType.ANY_OF
        assert len(clue.children) == 2
        assert all(child.owner == "suspect_basil" for child in clue.children)
        assert clue.to_dict() == data

    def test_unknown_type_rejected(self):
        with pytest.raises(CaseValidationError):
            Clue.from_dict({"owner": "x", "type": "telepathy", "text": ""}, 4)

    def test_missing_parameter_rejected(self):
        with pytest.raises(CaseValidationError):
            Clue.from_dict({"owner": "x", "type": "in_room", "text": ""}, 4)

    def test_out_of_range_row_rejected(self):
        with pytest.raises(CaseValidationError):
            Clue.from_dict({"owner": "x", "type": "in_row", "row": 5, "text": ""}, 4)

    def test_scope_includes_referenced_characters(self):
        clue = make_clue("suspect_alma", ClueType.BESIDE_CHARACTER,
                         character_id="suspect_bruno")
        assert clue.scope == frozenset({"suspect_alma", "suspect_bruno"})

    def test_clues_touching_index(self):
        case = make_test_case(clues=[
            make_clue("suspect_alma", ClueType.BESIDE_CHARACTER,
                      character_id="suspect_bruno"),
            make_clue("suspect_cora", ClueType.IN_ROW, row=3),
            make_clue("victim_vera", ClueType.IN_ROOM, room_id="study"),
        ])
        index = clues_touching(case)
        assert len(index["suspect_alma"]) == 1
        assert len(index["suspect_bruno"]) == 1  # via Alma's beside clue
        assert len(index["suspect_cora"]) == 1
        assert len(index["victim_vera"]) == 1
