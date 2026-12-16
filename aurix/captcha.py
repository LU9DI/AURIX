"""Synthetic-captcha reading with guardrails (own fixture only).

Vision/limit (Lucas, 2026-12-14): Aurix may read a captcha /
"I'm not a robot" check only with the user present and authorizing,
respecting sites that prohibit agents, never mass-bypassing
third-party protections, never involving credentials, and never
using an external solving service. This prototype's reader is
validated ONLY on Aurix's own synthetic bitmap fixture below;
a real third-party captcha is handed back to the present user to
solve themselves (``handoff_to_user``), not attempted. One attempt
per challenge: no retry/brute-force loop exists here.
"""
from __future__ import annotations

import random
from typing import Any

# Unambiguous charset (no I/L/O/0/1) and a 5x7 bitmap font of ours.
CHARSET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_G = {
"A":(".###.","#...#","#...#","#####","#...#","#...#","#...#"),
"B":("####.","#...#","#...#","####.","#...#","#...#","####."),
"C":(".####","#....","#....","#....","#....","#....",".####"),
"D":("####.","#...#","#...#","#...#","#...#","#...#","####."),
"E":("#####","#....","#....","####.","#....","#....","#####"),
"F":("#####","#....","#....","####.","#....","#....","#...."),
"G":(".####","#....","#....","#.###","#...#","#...#",".###."),
"H":("#...#","#...#","#...#","#####","#...#","#...#","#...#"),
"J":("..###","....#","....#","....#","....#","#...#",".###."),
"K":("#...#","#..#.","#.#..","##...","#.#..","#..#.","#...#"),
"M":("#...#","##.##","#.#.#","#.#.#","#...#","#...#","#...#"),
"N":("#...#","##..#","#.#.#","#..##","#...#","#...#","#...#"),
"P":("####.","#...#","#...#","####.","#....","#....","#...."),
"Q":(".###.","#...#","#...#","#...#","#.#.#","#..#.",".##.#"),
"R":("####.","#...#","#...#","####.","#.#..","#..#.","#...#"),
"S":(".####","#....","#....",".###.","....#","....#","####."),
"T":("#####","..#..","..#..","..#..","..#..","..#..","..#.."),
"U":("#...#","#...#","#...#","#...#","#...#","#...#",".###."),
"V":("#...#","#...#","#...#","#...#","#...#",".#.#.","..#.."),
"W":("#...#","#...#","#...#","#.#.#","#.#.#","##.##","#...#"),
"X":("#...#",".#.#.","..#..","..#..","..#..",".#.#.","#...#"),
"Y":("#...#","#...#",".#.#.","..#..","..#..","..#..","..#.."),
"Z":("#####","....#","...#.","..#..",".#...","#....","#####"),
"2":(".###.","#...#","....#","...#.","..#..",".#...","#####"),
"3":("####.","....#","....#",".###.","....#","....#","####."),
"4":("...#.","..##.",".#.#.","#..#.","#####","...#.","...#."),
"5":("#####","#....","####.","....#","....#","#...#",".###."),
"6":(".###.","#....","#....","####.","#...#","#...#",".###."),
"7":("#####","....#","...#.","..#..","..#..","..#..","..#.."),
"8":(".###.","#...#","#...#",".###.","#...#","#...#",".###."),
"9":(".###.","#...#","#...#",".####","....#","....#",".###."),
}
_CELL_W, _CELL_H = 7, 9  # 5x7 glyph + gap/padding (no clipping)

def render_synthetic(text: str, *, rng: random.Random,
                     noise: float = 0.02) -> list[str]:
    """Our own fixture challenge: bitmap grid, seeded noise/shift."""
    if not text or any(c not in _G for c in text):
        raise ValueError("synthetic text must use CHARSET")
    if not 0 <= noise <= 0.2:
        raise ValueError("noise must be in 0..0.2")
    width = _CELL_W * len(text)
    grid = [["."] * width for _ in range(_CELL_H)]
    for i, char in enumerate(text):
        dx, dy = rng.choice((-1, 0, 0, 1)), rng.choice((-1, 0, 0, 1))
        for y, row in enumerate(_G[char]):
            for x, px in enumerate(row):
                if px == "#":
                    gy, gx = 1 + y + dy, i * _CELL_W + 1 + x + dx
                    if 0 <= gy < _CELL_H and 0 <= gx < width:
                        grid[gy][gx] = "#"
    for y in range(_CELL_H):
        for x in range(width):
            if rng.random() < noise:
                grid[y][x] = "." if grid[y][x] == "#" else "#"
    return ["".join(row) for row in grid]

def _templates():
    """(char, 54-bit mask) for every glyph at every +-1 shift."""
    out = []
    for char, glyph in _G.items():
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                mask = 0
                for y, row in enumerate(glyph):
                    for x, px in enumerate(row):
                        gy, gx = 1 + y + dy, 1 + x + dx
                        if px == "#" and 0 <= gy < _CELL_H and 0 <= gx < _CELL_W:
                            mask |= 1 << (gy * _CELL_W + gx)
                out.append((char, mask, 0))
    return out

_TEMPLATES = _templates()

def _read_grid(grid: list[str]) -> str:
    if not isinstance(grid, list) or len(grid) != _CELL_H or \
            not grid[0] or len(grid[0]) % _CELL_W or \
            any(not isinstance(r, str) or len(r) != len(grid[0])
                or set(r) - {"#", "."} for r in grid):
        raise ValueError("invalid synthetic captcha grid")
    out = []
    for i in range(len(grid[0]) // _CELL_W):
        mask = 0
        for y in range(_CELL_H):
            for x in range(_CELL_W):
                if grid[y][i * _CELL_W + x] == "#":
                    mask |= 1 << (y * _CELL_W + x)
        out.append(min(_TEMPLATES,
                       key=lambda t: (mask ^ t[1]).bit_count() + t[2])[0])
    return "".join(out)

def attempt_read(grid: list[str], *, user_present: bool,
                 user_authorized: bool, site_prohibits_agents: bool,
                 own_fixture: bool, credential_involved: bool = False,
                 attempts_used: int = 0) -> dict[str, Any]:
    """Guardrailed single attempt; anything else hands off/refuses."""
    if credential_involved:
        return {"action": "refused",
                "reason": "credentials are never involved"}
    if attempts_used >= 1:
        return {"action": "refused",
                "reason": "one attempt per challenge; no retry loop"}
    if site_prohibits_agents:
        return {"action": "handoff_to_user",
                "reason": "site prohibits agents; user solves it"}
    if not user_present or not user_authorized:
        return {"action": "handoff_to_user",
                "reason": "requires the user present and authorizing"}
    if not own_fixture:
        return {"action": "handoff_to_user",
                "reason": "reader validated only on Aurix's own "
                          "synthetic fixture; user solves third-party "
                          "captchas themselves"}
    return {"action": "read", "text": _read_grid(grid),
            "reason": "own synthetic fixture, user present+authorizing"}
