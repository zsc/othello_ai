import pytest

from othello.coords import bit_to_index, coord_to_index, index_to_bit, index_to_coord


def test_coord_to_index_basic():
    assert coord_to_index("a1") == 0
    assert coord_to_index("h8") == 63
    assert coord_to_index("C4") == coord_to_index("c4")


@pytest.mark.parametrize("coord", ["a1", "h8", "c4", "d5", "e6"])
def test_roundtrip(coord: str):
    i = coord_to_index(coord)
    assert index_to_coord(i) == coord.lower()


def test_index_to_bit_and_back():
    for i in [0, 7, 8, 27, 63]:
        bit = index_to_bit(i)
        assert bit_to_index(bit) == i

