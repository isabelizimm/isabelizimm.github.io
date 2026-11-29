"""Build a crossword grid from the candidate pool.

Greedy placement: place the longest word in the middle, then for each
remaining candidate try every valid intersection with the existing words
and accept the placement with the most crossings.

Writes data/puzzle.json with cells, clues, and answers.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POOL_PATH = ROOT / "data" / "packages.json"
OUT_PATH = ROOT / "data" / "puzzle.json"

Direction = str  # "across" or "down"


@dataclass
class Placement:
    answer: str
    clue: str
    name: str
    row: int
    col: int
    direction: Direction


def can_place(grid: list[list[str | None]], word: str, row: int, col: int,
              direction: Direction, *, require_intersection: bool = True
              ) -> tuple[bool, int]:
    """Return (ok, intersection_count). Enforces standard crossword adjacency rules."""
    rows = len(grid)
    cols = len(grid[0])
    n = len(word)

    if direction == "across":
        if col < 0 or row < 0 or row >= rows or col + n > cols:
            return False, 0
        # No letter immediately before or after the word in the same row
        if col > 0 and grid[row][col - 1] is not None:
            return False, 0
        if col + n < cols and grid[row][col + n] is not None:
            return False, 0

        intersections = 0
        for i, ch in enumerate(word):
            r, c = row, col + i
            existing = grid[r][c]
            if existing is not None:
                if existing != ch:
                    return False, 0
                if (c > 0 and grid[r][c - 1] is not None) or (c + 1 < cols and grid[r][c + 1] is not None):
                    return False, 0
                intersections += 1
            else:
                # The cells perpendicular to a non-intersecting letter must be empty,
                # otherwise we'd accidentally extend another word.
                if r > 0 and grid[r - 1][c] is not None:
                    return False, 0
                if r < rows - 1 and grid[r + 1][c] is not None:
                    return False, 0
        if require_intersection and intersections == 0:
            return False, 0
        return True, intersections

    # down
    if row < 0 or col < 0 or col >= cols or row + n > rows:
        return False, 0
    if row > 0 and grid[row - 1][col] is not None:
        return False, 0
    if row + n < rows and grid[row + n][col] is not None:
        return False, 0

    intersections = 0
    for i, ch in enumerate(word):
        r, c = row + i, col
        existing = grid[r][c]
        if existing is not None:
            if existing != ch:
                return False, 0
            if (r > 0 and grid[r - 1][c] is not None) or (r + 1 < rows and grid[r + 1][c] is not None):
                return False, 0
            intersections += 1
        else:
            if c > 0 and grid[r][c - 1] is not None:
                return False, 0
            if c < cols - 1 and grid[r][c + 1] is not None:
                return False, 0
    if require_intersection and intersections == 0:
        return False, 0
    return True, intersections


def apply_placement(grid: list[list[str | None]], word: str, row: int, col: int,
                    direction: Direction) -> None:
    for i, ch in enumerate(word):
        if direction == "across":
            grid[row][col + i] = ch
        else:
            grid[row + i][col] = ch


def try_place_first(grid: list[list[str | None]], word: str) -> Placement | None:
    """Place the first word horizontally, roughly centered."""
    rows = len(grid)
    cols = len(grid[0])
    row = rows // 2
    col = max(0, (cols - len(word)) // 2)
    ok, _ = can_place(grid, word, row, col, "across", require_intersection=False)
    if not ok:
        return None
    apply_placement(grid, word, row, col, "across")
    return Placement(word, "", "", row, col, "across")


def find_best_placement(grid: list[list[str | None]], word: str
                        ) -> tuple[int, int, Direction, int] | None:
    """Return (row, col, direction, intersections) of the best placement, or None."""
    best: tuple[int, int, Direction, int] | None = None
    rows = len(grid)
    cols = len(grid[0])
    for r in range(rows):
        for c in range(cols):
            existing = grid[r][c]
            if existing is None:
                continue
            for i, ch in enumerate(word):
                if ch != existing:
                    continue
                # Try placing word so that word[i] sits at (r, c) -- both directions.
                # If existing letter is on a horizontal word, try placing the new word vertically.
                # Try both anyway and let can_place reject illegal ones.
                for direction in ("across", "down"):
                    if direction == "across":
                        nr, nc = r, c - i
                    else:
                        nr, nc = r - i, c
                    ok, inters = can_place(grid, word, nr, nc, direction)
                    if not ok:
                        continue
                    if best is None or inters > best[3]:
                        best = (nr, nc, direction, inters)
    return best


def build(pool: list[dict], rows: int, cols: int, target: int, seed: int
          ) -> tuple[list[list[str | None]], list[Placement]]:
    rng = random.Random(seed)
    # Sort by length desc, but shuffle within same-length buckets for variety per seed.
    buckets: dict[int, list[dict]] = {}
    for p in pool:
        buckets.setdefault(p["length"], []).append(p)
    for items in buckets.values():
        rng.shuffle(items)
    ordered: list[dict] = []
    for length in sorted(buckets.keys(), reverse=True):
        ordered.extend(buckets[length])

    grid: list[list[str | None]] = [[None] * cols for _ in range(rows)]
    placements: list[Placement] = []
    placed_answers: set[str] = set()

    # First word: pick the longest one that fits horizontally.
    for cand in ordered:
        if cand["length"] > cols:
            continue
        first = try_place_first(grid, cand["answer"])
        if first:
            first.clue = cand["clue"]
            first.name = cand["name"]
            placements.append(first)
            placed_answers.add(cand["answer"])
            break

    # Greedy: try every other candidate; accept best-fit placement.
    progressed = True
    while progressed and len(placements) < target:
        progressed = False
        for cand in ordered:
            if cand["answer"] in placed_answers:
                continue
            if len(placements) >= target:
                break
            best = find_best_placement(grid, cand["answer"])
            if best is None:
                continue
            r, c, direction, _ = best
            apply_placement(grid, cand["answer"], r, c, direction)
            placements.append(Placement(cand["answer"], cand["clue"], cand["name"],
                                        r, c, direction))
            placed_answers.add(cand["answer"])
            progressed = True

    return grid, placements


def number_cells(grid: list[list[str | None]]) -> dict[tuple[int, int], int]:
    """Standard crossword numbering: top-to-bottom, left-to-right. A cell starts
    an entry if (a) it's filled and (b) the cell before it in some direction is
    empty/edge and (c) the cell after it in that direction is filled."""
    rows = len(grid)
    cols = len(grid[0])
    numbers: dict[tuple[int, int], int] = {}
    n = 1
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] is None:
                continue
            starts_across = (c == 0 or grid[r][c - 1] is None) and \
                            (c + 1 < cols and grid[r][c + 1] is not None)
            starts_down = (r == 0 or grid[r - 1][c] is None) and \
                          (r + 1 < rows and grid[r + 1][c] is not None)
            if starts_across or starts_down:
                numbers[(r, c)] = n
                n += 1
    return numbers


def render_ascii(grid: list[list[str | None]],
                 numbers: dict[tuple[int, int], int]) -> str:
    """Pretty-print the grid for terminal inspection."""
    rows, cols = len(grid), len(grid[0])
    lines = []
    # Header column numbers
    header = "    " + " ".join(f"{c:>2}" for c in range(cols))
    lines.append(header)
    for r in range(rows):
        row_chars = []
        for c in range(cols):
            ch = grid[r][c]
            if ch is None:
                row_chars.append(" .")
            else:
                num = numbers.get((r, c))
                if num is not None:
                    row_chars.append(f"{num:>2}")
                else:
                    row_chars.append(f" {ch}")
        lines.append(f"{r:>2}: " + " ".join(row_chars))
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rows", type=int, default=8)
    ap.add_argument("--cols", type=int, default=8)
    ap.add_argument("--target", type=int, default=10,
                    help="how many words to place (default 10)")
    ap.add_argument("--seed", type=int, default=0, help="placement RNG seed")
    ap.add_argument("--search", type=int, default=0,
                    help="try this many seeds and keep the densest result")
    args = ap.parse_args()

    if not POOL_PATH.exists():
        print(f"error: {POOL_PATH} missing -- run fetch_packages.py first",
              file=sys.stderr)
        return 1
    pool = json.loads(POOL_PATH.read_text())

    seeds = [args.seed] if args.search <= 0 else list(range(args.seed,
                                                            args.seed + args.search))

    best: tuple[int, int, list[list[str | None]], list[Placement]] | None = None
    for s in seeds:
        grid, placements = build(pool, args.rows, args.cols, args.target, s)
        filled = sum(1 for row in grid for cell in row if cell is not None)
        score = (len(placements), filled)
        if best is None or score > best[:2]:
            best = (len(placements), filled, grid, placements)
            print(f"seed={s}: {len(placements)} words, {filled} filled cells -- new best")
        else:
            print(f"seed={s}: {len(placements)} words, {filled} filled cells")

    assert best is not None
    _, _, grid, placements = best

    numbers = number_cells(grid)
    print()
    print(render_ascii(grid, numbers))
    print()
    # Build numbered clue lists
    across, down = [], []
    for p in placements:
        num = numbers[(p.row, p.col)]
        entry = {
            "number": num,
            "row": p.row,
            "col": p.col,
            "answer": p.answer,
            "clue": p.clue,
            "name": p.name,
        }
        (across if p.direction == "across" else down).append(entry)
    across.sort(key=lambda x: x["number"])
    down.sort(key=lambda x: x["number"])

    print("ACROSS:")
    for e in across:
        print(f"  {e['number']:>2}. {e['answer']:<11} {e['clue']}")
    print("DOWN:")
    for e in down:
        print(f"  {e['number']:>2}. {e['answer']:<11} {e['clue']}")

    cells_out = []
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            if ch is None:
                continue
            entry = {"row": r, "col": c, "letter": ch}
            if (r, c) in numbers:
                entry["number"] = numbers[(r, c)]
            cells_out.append(entry)

    out = {
        "rows": args.rows,
        "cols": args.cols,
        "cells": cells_out,
        "across": across,
        "down": down,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(out, indent=2))
    print(f"\nWrote puzzle to {OUT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
