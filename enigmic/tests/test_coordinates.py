"""Tests for coordinate parsing, formatting, and direction math."""

import pytest

from enigmic.coordinates import (
    bit_to_cell,
    cell_bit,
    format_coordinate,
    is_directly_east_of,
    is_directly_north_of,
    is_directly_south_of,
    is_directly_west_of,
    is_east_of,
    is_north_of,
    is_orthogonally_adjacent,
    is_south_of,
    is_valid_cell,
    is_west_of,
    iter_cells,
    normalize_edge,
    orthogonal_neighbors,
    parse_coordinate,
)
from enigmic.errors import InvalidCoordinate


class TestParseCoordinate:
    def test_valid_coordinates(self):
        assert parse_coordinate("A1", 6) == (0, 0)
        assert parse_coordinate("B4", 6) == (3, 1)
        assert parse_coordinate("F6", 6) == (5, 5)
        assert parse_coordinate("H8", 8) == (7, 7)

    def test_lowercase_normalization(self):
        assert parse_coordinate("b4", 6) == (3, 1)
        assert parse_coordinate("f6", 6) == (5, 5)

    def test_whitespace_tolerated(self):
        assert parse_coordinate(" C3 ", 6) == (2, 2)

    def test_invalid_row(self):
        with pytest.raises(InvalidCoordinate):
            parse_coordinate("A0", 6)
        with pytest.raises(InvalidCoordinate):
            parse_coordinate("A7", 6)
        with pytest.raises(InvalidCoordinate):
            parse_coordinate("A99", 8)

    def test_invalid_column(self):
        with pytest.raises(InvalidCoordinate):
            parse_coordinate("G1", 6)  # G is column 7 on a 6-wide board
        with pytest.raises(InvalidCoordinate):
            parse_coordinate("Z1", 8)

    def test_malformed_text(self):
        for bad in ("", "44", "AA1", "A", "1A", "A-1", None):
            with pytest.raises(InvalidCoordinate):
                parse_coordinate(bad, 6)  # type: ignore[arg-type]

    def test_grid_size_boundaries(self):
        assert parse_coordinate("D4", 4) == (3, 3)
        with pytest.raises(InvalidCoordinate):
            parse_coordinate("E1", 4)
        assert parse_coordinate("H8", 8) == (7, 7)
        with pytest.raises(InvalidCoordinate):
            parse_coordinate("A1", 3)  # unsupported size
        with pytest.raises(InvalidCoordinate):
            parse_coordinate("A1", 9)  # unsupported size


class TestFormatCoordinate:
    def test_round_trip(self):
        for size in (4, 6, 8):
            for cell in iter_cells(size):
                assert parse_coordinate(format_coordinate(cell), size) == cell

    def test_examples(self):
        assert format_coordinate((0, 0)) == "A1"
        assert format_coordinate((3, 1)) == "B4"

    def test_invalid_cell(self):
        with pytest.raises(InvalidCoordinate):
            format_coordinate((0, 9))
        with pytest.raises(InvalidCoordinate):
            format_coordinate((-1, 0))


class TestGridHelpers:
    def test_is_valid_cell(self):
        assert is_valid_cell((0, 0), 4)
        assert is_valid_cell((3, 3), 4)
        assert not is_valid_cell((4, 0), 4)
        assert not is_valid_cell((0, -1), 4)

    def test_iter_cells_count(self):
        assert len(list(iter_cells(5))) == 25

    def test_orthogonal_neighbors_center(self):
        assert set(orthogonal_neighbors((2, 2), 6)) == {(1, 2), (3, 2), (2, 1), (2, 3)}

    def test_orthogonal_neighbors_corner(self):
        assert set(orthogonal_neighbors((0, 0), 6)) == {(0, 1), (1, 0)}

    def test_normalize_edge_symmetric(self):
        assert normalize_edge((1, 1), (1, 2)) == normalize_edge((1, 2), (1, 1))

    def test_cell_bit_round_trip(self):
        for size in (4, 8):
            for cell in iter_cells(size):
                bit = cell_bit(cell, size)
                assert bit_to_cell(bit.bit_length() - 1, size) == cell


class TestDirections:
    # (0, 0) is the northwest corner; row grows southward, column eastward.

    def test_north_south(self):
        assert is_north_of((0, 3), (2, 1))
        assert not is_north_of((2, 1), (0, 3))
        assert is_south_of((4, 0), (1, 5))
        assert not is_south_of((1, 5), (4, 0))

    def test_east_west(self):
        assert is_west_of((3, 0), (0, 4))
        assert not is_west_of((0, 4), (3, 0))
        assert is_east_of((0, 4), (3, 0))
        assert not is_east_of((3, 0), (0, 4))

    def test_same_position_is_no_direction(self):
        cell = (2, 2)
        assert not is_north_of(cell, cell)
        assert not is_south_of(cell, cell)
        assert not is_east_of(cell, cell)
        assert not is_west_of(cell, cell)

    def test_directly_north_requires_same_column(self):
        assert is_directly_north_of((0, 2), (4, 2))
        assert not is_directly_north_of((0, 1), (4, 2))
        assert not is_directly_north_of((4, 2), (0, 2))

    def test_directly_south_east_west(self):
        assert is_directly_south_of((4, 2), (0, 2))
        assert is_directly_east_of((3, 5), (3, 1))
        assert is_directly_west_of((3, 1), (3, 5))
        assert not is_directly_east_of((2, 5), (3, 1))

    def test_directly_does_not_require_adjacency(self):
        assert is_directly_north_of((0, 0), (5, 0))


class TestAdjacency:
    def test_horizontal_adjacency(self):
        assert is_orthogonally_adjacent((2, 2), (2, 3))
        assert is_orthogonally_adjacent((2, 3), (2, 2))

    def test_vertical_adjacency(self):
        assert is_orthogonally_adjacent((1, 4), (2, 4))

    def test_diagonal_is_not_adjacent(self):
        assert not is_orthogonally_adjacent((1, 1), (2, 2))
        assert not is_orthogonally_adjacent((2, 2), (1, 1))

    def test_distance_two_is_not_adjacent(self):
        assert not is_orthogonally_adjacent((0, 0), (0, 2))

    def test_same_cell_is_not_adjacent(self):
        assert not is_orthogonally_adjacent((3, 3), (3, 3))
