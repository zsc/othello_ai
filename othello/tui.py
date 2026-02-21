from __future__ import annotations

from . import game
from .constants import BLACK, WHITE
from .coords import index_to_coord


def render_board(state: game.State, *, show_legal: bool = True) -> str:
    legal = game.legal_moves(state) if show_legal and not game.is_terminal(state) else 0

    def cell_char(i: int) -> str:
        bit = 1 << i
        if state.black & bit:
            return "X"
        if state.white & bit:
            return "O"
        if legal & bit:
            return "*"
        return "."

    lines: list[str] = []
    lines.append("  a b c d e f g h")
    for rank in range(8, 0, -1):
        row = [cell_char((rank - 1) * 8 + file_idx) for file_idx in range(8)]
        lines.append(f"{rank} " + " ".join(row) + f" {rank}")
    lines.append("  a b c d e f g h")

    b, w = game.count_discs(state)
    side = "Black (X)" if state.to_move == BLACK else "White (O)"
    lines.append(f"To move: {side} | discs: X={b} O={w}")
    return "\n".join(lines)


def format_action(action: int) -> str:
    if action == -1:
        return "pass"
    return index_to_coord(action)

