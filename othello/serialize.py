from __future__ import annotations

from .constants import FULL_MASK
from .game import State


def hex64(x: int) -> str:
    return f"0x{x & FULL_MASK:016x}"


def parse_hex64(s: object) -> int:
    if not isinstance(s, str):
        raise ValueError("Expected hex string")
    text = s.strip().lower()
    if text.startswith("0x"):
        text = text[2:]
    if not text:
        raise ValueError("Empty hex string")
    v = int(text, 16)
    if v < 0 or v > FULL_MASK:
        raise ValueError("Hex value out of range")
    return v


def state_to_json(state: State) -> dict[str, object]:
    return {"black": hex64(state.black), "white": hex64(state.white), "to_move": state.to_move}


def state_from_json(obj: object) -> State:
    if not isinstance(obj, dict):
        raise ValueError("Expected state object")
    return State(
        black=parse_hex64(obj.get("black")),
        white=parse_hex64(obj.get("white")),
        to_move=int(obj.get("to_move")),
    )

