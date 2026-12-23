
"""Index manifest for ResearchXtract."""

import json
from pathlib import Path
from datetime import datetime


def create_manifest(index_path):
    """Store information about the saved index."""

    index_path = Path(index_path)

    if not index_path.exists():
        print("Manifest: Index file not found.")
        return False

    with open(index_path, "r", encoding="utf-8") as file:
        index_data = json.load(file)

    manifest = {
        "index_file": index_path.name,
        "format_version": index_data.get("format_version"),
        "total_documents": len(index_data.get("external_ids", [])),
        "created_at": datetime.now().isoformat(timespec="seconds")
    }

    manifest_path = index_path.parent / "manifest.json"

    with open(manifest_path, "w", encoding="utf-8") as file:
        json.dump(manifest, file, indent=4)

    print("Manifest created successfully.")
    return True
