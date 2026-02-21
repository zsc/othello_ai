from __future__ import annotations


def coord_to_index(coord: str) -> int:
    s = coord.strip().lower()
    if len(s) != 2:
        raise ValueError(f"Invalid coord: {coord!r}")

    file_ch, rank_ch = s[0], s[1]
    if file_ch < "a" or file_ch > "h":
        raise ValueError(f"Invalid file in coord: {coord!r}")
    if rank_ch < "1" or rank_ch > "8":
        raise ValueError(f"Invalid rank in coord: {coord!r}")

    file_idx = ord(file_ch) - ord("a")
    rank_idx = ord(rank_ch) - ord("1")
    return file_idx + rank_idx * 8


def index_to_coord(i: int) -> str:
    if i < 0 or i >= 64:
        raise ValueError(f"Invalid index: {i}")
    file_idx = i & 7
    rank_idx = (i >> 3) + 1
    return f"{chr(ord('a') + file_idx)}{rank_idx}"


def index_to_bit(i: int) -> int:
    if i < 0 or i >= 64:
        raise ValueError(f"Invalid index: {i}")
    return 1 << i


def bit_to_index(bit: int) -> int:
    if bit <= 0 or (bit & (bit - 1)) != 0:
        raise ValueError(f"Expected single-bit int, got: {bit!r}")
    i = bit.bit_length() - 1
    if i >= 64:
        raise ValueError(f"Bit out of range: {bit!r}")
    return i

