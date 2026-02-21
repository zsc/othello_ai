from othello.constants import BLACK
from othello.coords import index_to_coord
from othello.game import initial_state, legal_moves
from othello.bitboard import iter_bits


def test_initial_state_and_legal_moves():
    s = initial_state()
    assert s.to_move == BLACK

    moves = {index_to_coord(b.bit_length() - 1) for b in iter_bits(legal_moves(s))}
    assert moves == {"c4", "d3", "e6", "f5"}

