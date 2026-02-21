from othello.coords import coord_to_index, index_to_coord
from othello.game import apply_action, count_discs, initial_state, legal_moves
from othello.bitboard import iter_bits


def _moves_to_coords(moves_bb: int) -> set[str]:
    return {index_to_coord(b.bit_length() - 1) for b in iter_bits(moves_bb)}


def test_apply_c4_flips_and_white_reply_moves():
    s0 = initial_state()
    s1 = apply_action(s0, coord_to_index("c4"))
    b, w = count_discs(s1)
    assert (b, w) == (4, 1)

    white_moves = _moves_to_coords(legal_moves(s1))
    assert white_moves == {"c3", "c5", "e3"}

