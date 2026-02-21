from __future__ import annotations

from .constants import FULL_MASK, NOT_FILE_A, NOT_FILE_H


def shift_e(bb: int) -> int:
    return ((bb & NOT_FILE_H) << 1) & FULL_MASK


def shift_w(bb: int) -> int:
    return (bb & NOT_FILE_A) >> 1


def shift_n(bb: int) -> int:
    return (bb << 8) & FULL_MASK


def shift_s(bb: int) -> int:
    return bb >> 8


def shift_ne(bb: int) -> int:
    return ((bb & NOT_FILE_H) << 9) & FULL_MASK


def shift_nw(bb: int) -> int:
    return ((bb & NOT_FILE_A) << 7) & FULL_MASK


def shift_se(bb: int) -> int:
    return (bb & NOT_FILE_H) >> 7


def shift_sw(bb: int) -> int:
    return (bb & NOT_FILE_A) >> 9


_DIR_SHIFTS = (
    shift_e,
    shift_w,
    shift_n,
    shift_s,
    shift_ne,
    shift_nw,
    shift_se,
    shift_sw,
)


def gen_legal_moves(player: int, opp: int) -> int:
    empty = FULL_MASK ^ (player | opp)
    moves = 0
    for shift in _DIR_SHIFTS:
        t = shift(player) & opp
        for _ in range(5):
            t |= shift(t) & opp
        moves |= shift(t) & empty
    return moves


def calc_flips(move_bit: int, player: int, opp: int) -> int:
    if move_bit == 0 or (move_bit & (move_bit - 1)) != 0:
        raise ValueError(f"Expected single-bit move, got: {move_bit!r}")
    if (move_bit & (player | opp)) != 0:
        raise ValueError("Move square is not empty")

    flips = 0
    for shift in _DIR_SHIFTS:
        captured = 0
        x = shift(move_bit)
        if (x & opp) == 0:
            continue
        while x and (x & opp):
            captured |= x
            x = shift(x)
        if x & player:
            flips |= captured
    return flips


def iter_bits(bb: int):
    while bb:
        lsb = bb & -bb
        yield lsb
        bb ^= lsb

