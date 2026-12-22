
"""Indexer process for ResearchXtract."""

from pathlib import Path
from researchxtract.core.search_engine import SearchEngine
from researchxtract.core.corpus import iter_jsonl


def run_indexer(corpus_path: str, index_path: str):
    """Build and save the search index."""

    print("Indexer process started")

    try:
        documents = iter_jsonl(corpus_path)

        # Build index using the existing DSA SearchEngine
        engine = SearchEngine.build(documents)

        # Save index using existing atomic persistence
        engine.save(Path(index_path))

        print("Index built and saved successfully")
        return True

    except Exception as error:
        print(f"Indexer failed: {error}")
        return False
