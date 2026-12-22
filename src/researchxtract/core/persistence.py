
"""Save and load the index with atomic writes and backups."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from .inverted_index import InvertedIndex


def save_index(index: InvertedIndex, path: str | Path) -> None:
    if not index.is_finalized:
        raise RuntimeError("Call index.finalize() before saving")

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    tmp = path.with_name(path.name + ".tmp")
    backup = path.with_name(path.name + ".bak")

    # Write the new index to a temporary file
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(index.to_dict(), f, separators=(",", ":"))
        f.flush()
        os.fsync(f.fileno())

    # Back up the previous index before replacing it
    if path.exists():
        try:
            load_index(path)
            shutil.copy2(path, backup)
        except Exception:
            print("Warning: Existing index is invalid; backup not updated.")

    # Replace the old index only after the new file is ready
    os.replace(tmp, path)


def load_index(path: str | Path) -> InvertedIndex:
    with open(path, "r", encoding="utf-8") as f:
        return InvertedIndex.from_dict(json.load(f))
