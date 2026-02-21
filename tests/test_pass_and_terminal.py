import pytest

from othello.constants import BLACK, WHITE
from othello.coords import coord_to_index
from othello.game import State, apply_action, is_terminal, legal_actions, winner


def test_pass_when_no_moves_only():
    # a1 = White, b1 = Black, everything else empty; Black has no legal moves, White has.
    s = State(
        black=1 << coord_to_index("b1"),
        white=1 << coord_to_index("a1"),
        to_move=BLACK,
    )
    assert legal_actions(s) == [-1]
    s2 = apply_action(s, -1)
    assert s2.to_move == WHITE


def test_terminal_and_winner_when_both_no_moves():
    # With no opponent discs, neither side can ever capture; terminal by "both have no moves".
    s = State(black=1 << coord_to_index("a1"), white=0, to_move=BLACK)
    assert is_terminal(s) is True
    assert winner(s) == BLACK


def test_winner_raises_when_not_terminal():
    from othello.game import initial_state

    with pytest.raises(ValueError):
        winner(initial_state())

