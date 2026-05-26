"""Build a candidate pool of PyPI packages for the crossword puzzle.

Downloads the top-pypi-packages list, queries each package's PyPI JSON
endpoint for its summary, filters/scrubs, and writes the survivors to
data/packages.json.

PyPI responses are cached under .cache/pypi/ so re-runs are free.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / ".cache" / "pypi"
OUT_PATH = ROOT / "data" / "packages.json"

TOP_PACKAGES_URL = "https://hugovk.github.io/top-pypi-packages/top-pypi-packages.min.json"
PYPI_JSON_URL = "https://pypi.org/pypi/{name}/json"

NAME_RE = re.compile(r"^[A-Za-z]{3,10}$")
MIN_SUMMARY_LEN = 25
MAX_SUMMARY_LEN = 160

PLACEHOLDER_SUMMARIES = {
    "unknown", "none", "n/a", "tbd", "todo",
    "a python package", "python package", "no description",
}


def fetch_top_packages(limit: int) -> list[str]:
    """Return up to `limit` package names from the top-pypi-packages list."""
    print(f"Fetching top {limit} packages from {TOP_PACKAGES_URL}...")
    resp = requests.get(TOP_PACKAGES_URL, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    rows = data["rows"] if isinstance(data, dict) and "rows" in data else data
    names = [row["project"] for row in rows[:limit]]
    print(f"  got {len(names)} names")
    return names


def fetch_pypi_meta(name: str) -> dict | None:
    """Fetch the PyPI JSON for `name`, using on-disk cache. Returns None on failure."""
    cache_path = CACHE_DIR / f"{name}.json"
    if cache_path.exists():
        try:
            return json.loads(cache_path.read_text())
        except json.JSONDecodeError:
            cache_path.unlink()

    try:
        resp = requests.get(PYPI_JSON_URL.format(name=name), timeout=15)
    except requests.RequestException as e:
        print(f"  ! {name}: request failed: {e}")
        return None
    if resp.status_code != 200:
        return None

    data = resp.json()
    cache_path.write_text(json.dumps(data))
    # Be polite to PyPI
    time.sleep(0.05)
    return data


def is_clean_name(name: str) -> bool:
    """Names must be a single alpha word, 3-10 chars, to fit a crossword cell."""
    return bool(NAME_RE.match(name))


def is_usable_summary(name: str, summary: str) -> bool:
    if not summary:
        return False
    s = summary.strip()
    if len(s) < MIN_SUMMARY_LEN or len(s) > MAX_SUMMARY_LEN:
        return False
    if s.lower() in PLACEHOLDER_SUMMARIES:
        return False
    # Reject if the summary is essentially just the name
    bare = re.sub(r"[^a-z]", "", s.lower())
    if bare == name.lower():
        return False
    # Reject if the summary is mostly non-ASCII (likely non-English)
    ascii_chars = sum(1 for c in s if ord(c) < 128)
    if ascii_chars / max(len(s), 1) < 0.9:
        return False
    return True


def scrub_name(name: str, summary: str) -> str:
    """Replace whole-word occurrences of the package name with ___."""
    # Match the name as a whole word, case-insensitively. Also catch a few
    # common stems (drop trailing 'py', e.g. "numpy" -> also blank "num"?
    # No - too aggressive). Just the name itself, plus trailing-py-stripped
    # if name ends in 'py' and the stem is >=4 chars.
    patterns = [name]
    if name.lower().endswith("py") and len(name) >= 6:
        patterns.append(name[:-2])
    if name.lower().startswith("py") and len(name) >= 5:
        patterns.append(name[2:])
    scrubbed = summary
    for p in patterns:
        scrubbed = re.sub(rf"\b{re.escape(p)}\b", "___", scrubbed, flags=re.IGNORECASE)
    return scrubbed


def build_pool(limit: int, target: int) -> list[dict]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    names = fetch_top_packages(limit)

    pool: list[dict] = []
    seen_answers: set[str] = set()

    for i, name in enumerate(names, 1):
        if not is_clean_name(name):
            continue
        answer = name.upper()
        if answer in seen_answers:
            continue

        meta = fetch_pypi_meta(name)
        if not meta:
            continue
        summary = (meta.get("info") or {}).get("summary") or ""
        if not is_usable_summary(name, summary):
            continue

        clue = scrub_name(name, summary).strip()
        if "___" not in clue:
            # The summary never mentioned the name -- nothing to scrub --
            # which means it's a totally fair clue. Keep it.
            pass

        pool.append({
            "name": name,
            "answer": answer,
            "length": len(answer),
            "clue": clue,
            "raw_summary": summary,
            "rank": i,
        })
        seen_answers.add(answer)

        if len(pool) >= target:
            break

        if i % 50 == 0:
            print(f"  scanned {i} / {len(names)}, pool={len(pool)}")

    print(f"Done. {len(pool)} candidates after filtering.")
    return pool


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, default=500,
                    help="how many top packages to scan (default 500)")
    ap.add_argument("--target", type=int, default=100,
                    help="stop once we have this many candidates (default 100)")
    args = ap.parse_args()

    pool = build_pool(limit=args.limit, target=args.target)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(pool, indent=2))
    print(f"Wrote {len(pool)} candidates to {OUT_PATH.relative_to(ROOT)}")

    # Print a small sample for the user to eyeball
    print("\nSample (first 10):")
    for p in pool[:10]:
        print(f"  [{p['length']:>2}] {p['answer']:<12} {p['clue'][:80]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
