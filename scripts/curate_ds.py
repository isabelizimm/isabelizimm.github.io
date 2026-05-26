"""Filter the candidate pool down to data-science-themed packages with usable clues.

Overwrites data/packages.json with the curated subset.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POOL_PATH = ROOT / "data" / "packages.json"

DS_ANSWERS = {
    # Core scientific / array
    "NUMPY", "SCIPY", "SYMPY", "NUMBA", "CYTHON", "XARRAY",
    # Dataframes
    "PANDAS", "POLARS", "DASK", "NARWHALS", "PYARROW",
    # Viz
    "MATPLOTLIB", "SEABORN", "PLOTLY", "BOKEH", "ALTAIR", "PLOTNINE",
    # ML / DL
    "TORCH", "TENSORFLOW", "SHAP", "DATASETS",
    # NLP / text
    "SPACY", "GENSIM", "TIKTOKEN", "REGEX",
    # Stats / probabilistic
    "PYMC", "PATSY",
    # Notebook / interactive
    "JUPYTER", "IPYTHON", "IPYKERNEL", "NOTEBOOK", "NBFORMAT",
    # Graphs / geo / images
    "NETWORKX", "SHAPELY", "PILLOW",
    # Utility-but-useful
    "JOBLIB", "FAKER", "TQDM", "OPENPYXL", "PYDANTIC", "ORJSON",
}
WEAK_PHRASES = {
    "python package", "___ python package", "___ python-package",
    "___ metapackage", "multi-backend ___", "___ in-process database",
}


def main() -> None:
    pool = json.loads(POOL_PATH.read_text())
    subset, dropped = [], []
    for p in pool:
        if p["answer"] not in DS_ANSWERS:
            continue
        if p["clue"].lower().strip().rstrip(".") in WEAK_PHRASES:
            dropped.append(p)
            continue
        if len(p["clue"]) < 18:
            dropped.append(p)
            continue
        subset.append(p)
    print(f"DS subset: {len(subset)}")
    for p in sorted(subset, key=lambda x: x["length"]):
        print(f"  [{p['length']:>2}] {p['answer']:<12} {p['clue'][:75]}")
    if dropped:
        print(f"\nDropped {len(dropped)} weak: {[p['answer'] for p in dropped]}")
    POOL_PATH.write_text(json.dumps(subset, indent=2))


if __name__ == "__main__":
    main()
