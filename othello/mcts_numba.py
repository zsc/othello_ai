from __future__ import annotations

import math
import random
import time

import numpy as np

try:
    import numba  # noqa: F401
    from numba import njit
except Exception as e:  # pragma: no cover
    raise ImportError("Numba backend requires `numba` to be installed") from e

from . import game
from .mcts import ActionStat, Node, SearchResult

_U64 = np.uint64
_I8 = np.int8

FULL_MASK = _U64(0xFFFFFFFFFFFFFFFF)
FILE_A = _U64(0x0101010101010101)
FILE_H = _U64(0x8080808080808080)
NOT_FILE_A = FULL_MASK ^ FILE_A
NOT_FILE_H = FULL_MASK ^ FILE_H

CORNERS = _U64(1) | (_U64(1) << _U64(7)) | (_U64(1) << _U64(56)) | (_U64(1) << _U64(63))
EDGES_ALL = (_U64(0xFF) | _U64(0xFF00000000000000) | FILE_A | FILE_H) & FULL_MASK
EDGES = EDGES_ALL & (FULL_MASK ^ CORNERS)

ROLLOUT_RANDOM = _I8(0)
ROLLOUT_BIAS = _I8(1)


@njit(cache=True)
def _shift_e(bb: np.uint64) -> np.uint64:
    return ((bb & NOT_FILE_H) << _U64(1)) & FULL_MASK


@njit(cache=True)
def _shift_w(bb: np.uint64) -> np.uint64:
    return (bb & NOT_FILE_A) >> _U64(1)


@njit(cache=True)
def _shift_n(bb: np.uint64) -> np.uint64:
    return (bb << _U64(8)) & FULL_MASK


@njit(cache=True)
def _shift_s(bb: np.uint64) -> np.uint64:
    return bb >> _U64(8)


@njit(cache=True)
def _shift_ne(bb: np.uint64) -> np.uint64:
    return ((bb & NOT_FILE_H) << _U64(9)) & FULL_MASK


@njit(cache=True)
def _shift_nw(bb: np.uint64) -> np.uint64:
    return ((bb & NOT_FILE_A) << _U64(7)) & FULL_MASK


@njit(cache=True)
def _shift_se(bb: np.uint64) -> np.uint64:
    return (bb & NOT_FILE_H) >> _U64(7)


@njit(cache=True)
def _shift_sw(bb: np.uint64) -> np.uint64:
    return (bb & NOT_FILE_A) >> _U64(9)


@njit(cache=True)
def _gen_legal_moves(player: np.uint64, opp: np.uint64) -> np.uint64:
    empty = FULL_MASK ^ (player | opp)
    moves = _U64(0)

    # E
    t = _shift_e(player) & opp
    for _ in range(5):
        t |= _shift_e(t) & opp
    moves |= _shift_e(t) & empty

    # W
    t = _shift_w(player) & opp
    for _ in range(5):
        t |= _shift_w(t) & opp
    moves |= _shift_w(t) & empty

    # N
    t = _shift_n(player) & opp
    for _ in range(5):
        t |= _shift_n(t) & opp
    moves |= _shift_n(t) & empty

    # S
    t = _shift_s(player) & opp
    for _ in range(5):
        t |= _shift_s(t) & opp
    moves |= _shift_s(t) & empty

    # NE
    t = _shift_ne(player) & opp
    for _ in range(5):
        t |= _shift_ne(t) & opp
    moves |= _shift_ne(t) & empty

    # NW
    t = _shift_nw(player) & opp
    for _ in range(5):
        t |= _shift_nw(t) & opp
    moves |= _shift_nw(t) & empty

    # SE
    t = _shift_se(player) & opp
    for _ in range(5):
        t |= _shift_se(t) & opp
    moves |= _shift_se(t) & empty

    # SW
    t = _shift_sw(player) & opp
    for _ in range(5):
        t |= _shift_sw(t) & opp
    moves |= _shift_sw(t) & empty

    return moves


@njit(cache=True)
def _calc_flips(move_bit: np.uint64, player: np.uint64, opp: np.uint64) -> np.uint64:
    flips = _U64(0)

    # E
    captured = _U64(0)
    x = _shift_e(move_bit)
    if x & opp:
        while x and (x & opp):
            captured |= x
            x = _shift_e(x)
        if x & player:
            flips |= captured

    # W
    captured = _U64(0)
    x = _shift_w(move_bit)
    if x & opp:
        while x and (x & opp):
            captured |= x
            x = _shift_w(x)
        if x & player:
            flips |= captured

    # N
    captured = _U64(0)
    x = _shift_n(move_bit)
    if x & opp:
        while x and (x & opp):
            captured |= x
            x = _shift_n(x)
        if x & player:
            flips |= captured

    # S
    captured = _U64(0)
    x = _shift_s(move_bit)
    if x & opp:
        while x and (x & opp):
            captured |= x
            x = _shift_s(x)
        if x & player:
            flips |= captured

    # NE
    captured = _U64(0)
    x = _shift_ne(move_bit)
    if x & opp:
        while x and (x & opp):
            captured |= x
            x = _shift_ne(x)
        if x & player:
            flips |= captured

    # NW
    captured = _U64(0)
    x = _shift_nw(move_bit)
    if x & opp:
        while x and (x & opp):
            captured |= x
            x = _shift_nw(x)
        if x & player:
            flips |= captured

    # SE
    captured = _U64(0)
    x = _shift_se(move_bit)
    if x & opp:
        while x and (x & opp):
            captured |= x
            x = _shift_se(x)
        if x & player:
            flips |= captured

    # SW
    captured = _U64(0)
    x = _shift_sw(move_bit)
    if x & opp:
        while x and (x & opp):
            captured |= x
            x = _shift_sw(x)
        if x & player:
            flips |= captured

    return flips


@njit(cache=True)
def _popcount64(x: np.uint64) -> np.uint64:
    # Hacker's Delight popcount
    x = x - ((x >> _U64(1)) & _U64(0x5555555555555555))
    x = (x & _U64(0x3333333333333333)) + ((x >> _U64(2)) & _U64(0x3333333333333333))
    x = (x + (x >> _U64(4))) & _U64(0x0F0F0F0F0F0F0F0F)
    x = x + (x >> _U64(8))
    x = x + (x >> _U64(16))
    x = x + (x >> _U64(32))
    return x & _U64(0x7F)


@njit(cache=True)
def _rng_next(state: np.uint64) -> tuple[np.uint64, np.uint64]:
    # xorshift64*
    x = state
    x ^= x >> _U64(12)
    x ^= x << _U64(25)
    x ^= x >> _U64(27)
    state = x
    return state, x * _U64(2685821657736338717)


@njit(cache=True)
def _lsb(bb: np.uint64) -> np.uint64:
    return bb & (_U64(0) - bb)


@njit(cache=True)
def _choose_random_bit(bb: np.uint64, rng_state: np.uint64) -> tuple[np.uint64, np.uint64]:
    count = int(_popcount64(bb))
    rng_state, r = _rng_next(rng_state)
    k = int(r % _U64(count))
    x = bb
    for _ in range(k):
        bit = _lsb(x)
        x ^= bit
    return _lsb(x), rng_state


@njit(cache=True)
def _rollout_winner(
    black: np.uint64,
    white: np.uint64,
    to_move: np.int8,
    rng_state: np.uint64,
    rollout_policy: np.int8,
) -> np.int8:
    while True:
        occ = black | white
        if occ == FULL_MASK:
            break

        if to_move == _I8(1):
            player = black
            opp = white
        else:
            player = white
            opp = black

        moves = _gen_legal_moves(player, opp)
        if moves == _U64(0):
            # pass; terminal if opponent also has no moves
            to_move = _I8(-to_move)
            if to_move == _I8(1):
                player2 = black
                opp2 = white
            else:
                player2 = white
                opp2 = black
            if _gen_legal_moves(player2, opp2) == _U64(0):
                break
            continue

        if rollout_policy == ROLLOUT_BIAS:
            corner_moves = moves & CORNERS
            if corner_moves:
                move_bit, rng_state = _choose_random_bit(corner_moves, rng_state)
            else:
                edge_moves = moves & EDGES
                if edge_moves:
                    move_bit, rng_state = _choose_random_bit(edge_moves, rng_state)
                else:
                    move_bit, rng_state = _choose_random_bit(moves, rng_state)
        else:
            move_bit, rng_state = _choose_random_bit(moves, rng_state)

        flips = _calc_flips(move_bit, player, opp)
        player2 = (player | move_bit) ^ flips
        opp2 = opp ^ flips

        if to_move == _I8(1):
            black = player2
            white = opp2
        else:
            white = player2
            black = opp2
        to_move = _I8(-to_move)

    b = int(_popcount64(black))
    w = int(_popcount64(white))
    if b > w:
        return _I8(1)
    if w > b:
        return _I8(-1)
    return _I8(0)


def _reward_for_node(*, winner: int | None, to_move: int) -> float:
    if winner is None:
        return 0.5
    return 1.0 if winner == -to_move else 0.0


def mcts_search_numba(
    state: game.State,
    *,
    time_limit_s: float = 0.5,
    iter_limit: int | None = None,
    c: float = 1.4,
    seed: int | None = None,
    rollout: str = "random",
) -> SearchResult:
    if game.is_terminal(state):
        raise ValueError("mcts_search_numba() called on terminal state")

    root_actions = game.legal_actions(state)
    if root_actions == [-1]:
        return SearchResult(action=-1, sims=0, stat=None)
    if not root_actions:
        raise ValueError("No legal actions from non-terminal state")

    rng = random.Random(seed)
    root = Node(state)

    if iter_limit is not None and iter_limit > 0:
        deadline = None
        max_iters = iter_limit
    else:
        max_iters = 1_000_000_000
        deadline = time.perf_counter() + max(0.0, time_limit_s)

    rollout_policy = ROLLOUT_RANDOM if rollout == "random" else ROLLOUT_BIAS if rollout == "bias" else None
    if rollout_policy is None:
        raise ValueError(f"Unknown rollout policy: {rollout!r}")

    iters = 0
    while iters < max_iters:
        if deadline is not None and time.perf_counter() >= deadline and iters > 0:
            break
        iters += 1

        node = root

        # Selection
        while not game.is_terminal(node.state) and not node.untried_actions:
            node = node.uct_select_child(c=c)

        # Expansion
        if not game.is_terminal(node.state) and node.untried_actions:
            action = rng.choice(node.untried_actions)
            node.untried_actions.remove(action)
            next_state = game.apply_action(node.state, action)
            child = Node(next_state, parent=node)
            node.children[action] = child
            node = child

        # Simulation (Numba)
        if game.is_terminal(node.state):
            win = game.winner(node.state)
        else:
            sim_seed = rng.getrandbits(64) or 1
            winner_i8 = int(
                _rollout_winner(
                    _U64(node.state.black),
                    _U64(node.state.white),
                    _I8(node.state.to_move),
                    _U64(sim_seed),
                    rollout_policy,
                )
            )
            win = None if winner_i8 == 0 else winner_i8

        # Backpropagation
        while node is not None:
            node.N += 1
            node.W += _reward_for_node(winner=win, to_move=node.state.to_move)
            node = node.parent

    if not root.children:
        return SearchResult(action=rng.choice(root_actions), sims=root.N, stat=None)

    best_action, best_node = max(root.children.items(), key=lambda kv: kv[1].N)
    stat = ActionStat(action=best_action, visits=best_node.N, q=best_node.W / best_node.N)
    return SearchResult(action=best_action, sims=root.N, stat=stat)

