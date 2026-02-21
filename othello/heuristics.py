from __future__ import annotations

from .constants import CORNERS, EDGES


def classify_action(action: int) -> int:
    bit = 1 << action
    if bit & CORNERS:
        return 2
    if bit & EDGES:
        return 1
    return 0

