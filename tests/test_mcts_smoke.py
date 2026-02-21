from othello.game import State, initial_state, legal_actions
from othello.mcts import mcts_best_action
from othello.coords import coord_to_index
from othello.constants import BLACK


def test_mcts_returns_legal_action_initial():
    s = initial_state()
    action = mcts_best_action(s, time_limit_s=0.05, seed=0)
    assert action in legal_actions(s)


def test_mcts_returns_pass_when_only_pass():
    s = State(
        black=1 << coord_to_index("b1"),
        white=1 << coord_to_index("a1"),
        to_move=BLACK,
    )
    assert legal_actions(s) == [-1]
    action = mcts_best_action(s, time_limit_s=0.01, seed=0)
    assert action == -1

