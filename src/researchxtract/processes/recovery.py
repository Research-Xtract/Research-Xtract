
"""Crash recovery for ResearchXtract."""

import shutil
from pathlib import Path
from researchxtract.core.search_engine import SearchEngine


def recover_index(index_path):
    """Load the index or recover it from a valid backup."""

    path = Path(index_path)
    backup_path = Path(str(path) + ".bak")

    # Try loading the main index first
    if path.exists():
        try:
            engine = SearchEngine.load(path)

            # Save a backup of the valid index
            shutil.copy2(path, backup_path)

            print("Recovery: Previous valid index loaded successfully.")
            print("Recovery: Backup created successfully.")
            return engine

        except Exception as error:
            print(f"Recovery: Main index is invalid: {error}")

    # Try loading the backup
    if backup_path.exists():
        try:
            engine = SearchEngine.load(backup_path)

            # Restore the main index from the backup
            shutil.copy2(backup_path, path)

            print("Recovery: Backup loaded and main index restored.")
            return engine

        except Exception as error:
            print(f"Recovery: Backup is also invalid: {error}")

    print("Recovery: No valid index or backup found.")
    return None
