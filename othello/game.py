from __future__ import annotations

from dataclasses import dataclass

from . import bitboard as bb
from .constants import BLACK, FULL_MASK, WHITE
from .coords import bit_to_index, coord_to_index, index_to_bit


@dataclass(slots=True, frozen=True)
class State:
    black: int
    white: int
    to_move: int  # BLACK or WHITE


def initial_state() -> State:
    black = index_to_bit(coord_to_index("d5")) | index_to_bit(coord_to_index("e4"))
    white = index_to_bit(coord_to_index("d4")) | index_to_bit(coord_to_index("e5"))
    return State(black=black, white=white, to_move=BLACK)


def count_discs(state: State) -> tuple[int, int]:
    return state.black.bit_count(), state.white.bit_count()


def occupied(state: State) -> int:
    return state.black | state.white


def empty(state: State) -> int:
    return FULL_MASK ^ occupied(state)


def _player_opp_bitboards(state: State) -> tuple[int, int]:
    if state.to_move == BLACK:
        return state.black, state.white
    if state.to_move == WHITE:
        return state.white, state.black
    raise ValueError(f"Invalid to_move: {state.to_move!r}")


def legal_moves(state: State) -> int:
    player, opp = _player_opp_bitboards(state)
    return bb.gen_legal_moves(player, opp)


def legal_actions(state: State) -> list[int]:
    if is_terminal(state):
        return []
    moves = legal_moves(state)
    if moves == 0:
        return [-1]
    return sorted(bit_to_index(b) for b in bb.iter_bits(moves))


def apply_action(state: State, action: int) -> State:
    if is_terminal(state):
        raise ValueError("Cannot apply action to terminal state")

    if action == -1:
        if legal_moves(state) != 0:
            raise ValueError("PASS is only legal when no legal moves exist")
        return State(black=state.black, white=state.white, to_move=-state.to_move)

    if action < 0 or action >= 64:
        raise ValueError(f"Invalid action: {action!r}")

    move_bit = 1 << action
    moves = legal_moves(state)
    if (moves & move_bit) == 0:
        raise ValueError(f"Illegal move: {action}")

    if state.to_move == BLACK:
        player, opp = state.black, state.white
        flips = bb.calc_flips(move_bit, player, opp)
        player2 = (player | move_bit) ^ flips
        opp2 = opp ^ flips
        return State(black=player2, white=opp2, to_move=WHITE)

    if state.to_move == WHITE:
        player, opp = state.white, state.black
        flips = bb.calc_flips(move_bit, player, opp)
        player2 = (player | move_bit) ^ flips
        opp2 = opp ^ flips
        return State(black=opp2, white=player2, to_move=BLACK)

    raise ValueError(f"Invalid to_move: {state.to_move!r}")


def is_terminal(state: State) -> bool:
    if occupied(state) == FULL_MASK:
        return True
    if legal_moves(state) != 0:
        return False
    other = State(black=state.black, white=state.white, to_move=-state.to_move)
    return legal_moves(other) == 0


def winner(state: State) -> int | None:
    if not is_terminal(state):
        raise ValueError("winner() is only valid for terminal states")
    b, w = count_discs(state)
    if b > w:
        return BLACK
    if w > b:
        return WHITE
    return None
