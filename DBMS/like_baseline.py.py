"""MySQL LIKE baseline for ResearchXtract.

Searches only real OpenAlex corpus versions 2 and 3. Default semantics are
Boolean AND: every unique query term must occur in search_text. Results are
unranked and sorted by paper_id for reproducible baseline comparisons.
"""

import re
from statistics import mean, median
from time import perf_counter

import mysql.connector

from db import get_connection


RESEARCH_CORPUS_VERSIONS = (2, 3)
DEFAULT_RESULT_LIMIT = 10
DEFAULT_REPEATS = 5


def tokenize_query(query):
    """Return unique alphanumeric query terms, preserving their order."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Please enter a non-empty search query.")

    tokens = re.findall(r"[^\W_]+", query.casefold(), flags=re.UNICODE)
    tokens = list(dict.fromkeys(tokens))

    if not tokens:
        raise ValueError("The query does not contain searchable terms.")

    return tokens


def build_like_query(
    query,
    limit=DEFAULT_RESULT_LIMIT,
    match_mode="AND",
    corpus_versions=RESEARCH_CORPUS_VERSIONS,
):
    """Build a parameterized SQL LIKE query and its parameters."""
    tokens = tokenize_query(query)

    if not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be an integer between 1 and 100.")

    mode = match_mode.upper()
    if mode not in {"AND", "OR"}:
        raise ValueError("match_mode must be 'AND' or 'OR'.")

    versions = tuple(corpus_versions)
    if not versions or any(not isinstance(version, int) for version in versions):
        raise ValueError("corpus_versions must contain one or more integers.")

    version_placeholders = ", ".join(["%s"] * len(versions))
    term_conditions = ["search_text LIKE %s"] * len(tokens)
    term_operator = f" {mode} "

    sql = f"""
        SELECT
            paper_id,
            title,
            publication_year,
            venue,
            doi,
            corpus_version
        FROM papers
        WHERE corpus_version IN ({version_placeholders})
          AND ({term_operator.join(term_conditions)})
        ORDER BY paper_id ASC
        LIMIT %s
    """

    # All query values are passed as parameters, not interpolated into SQL.
    like_parameters = tuple(f"%{token}%" for token in tokens)
    parameters = versions + like_parameters + (limit,)

    return sql, parameters


def search_like(
    query,
    limit=DEFAULT_RESULT_LIMIT,
    match_mode="AND",
    corpus_versions=RESEARCH_CORPUS_VERSIONS,
):
    """Execute one MySQL LIKE search and return matching paper rows."""
    sql, parameters = build_like_query(
        query=query,
        limit=limit,
        match_mode=match_mode,
        corpus_versions=corpus_versions,
    )

    connection = None
    cursor = None

    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(sql, parameters)
        return cursor.fetchall()
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None and connection.is_connected():
            connection.close()


def benchmark_like(
    query,
    limit=DEFAULT_RESULT_LIMIT,
    match_mode="AND",
    repeats=DEFAULT_REPEATS,
    corpus_versions=RESEARCH_CORPUS_VERSIONS,
):
    """Repeat the LIKE query and measure SQL execution plus result fetching.

    Database connection setup is excluded from the timed section. All runs
    use the same open connection and identical SQL and parameter values.
    """
    if not isinstance(repeats, int) or not 1 <= repeats <= 30:
        raise ValueError("repeats must be an integer between 1 and 30.")

    sql, parameters = build_like_query(
        query=query,
        limit=limit,
        match_mode=match_mode,
        corpus_versions=corpus_versions,
    )

    connection = None
    cursor = None
    timings_ms = []
    rows = []

    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)

        for _ in range(repeats):
            start = perf_counter()
            cursor.execute(sql, parameters)
            rows = cursor.fetchall()
            timings_ms.append((perf_counter() - start) * 1000)
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None and connection.is_connected():
            connection.close()

    return {
        "results": rows,
        "result_count": len(rows),
        "timings_ms": timings_ms,
        "average_ms": mean(timings_ms),
        "median_ms": median(timings_ms),
        "minimum_ms": min(timings_ms),
        "maximum_ms": max(timings_ms),
    }


def main():
    print("ResearchXtract — MySQL LIKE Baseline")
    print("Corpus versions:", RESEARCH_CORPUS_VERSIONS)
    print("Default matching: AND (all query terms must match)")
    print("Results are unranked and ordered by paper_id.")
    print("Type 'exit' to quit.\n")

    while True:
        try:
            query = input("Search query: ").strip()

            if query.casefold() in {"exit", "quit"}:
                print("Exiting LIKE baseline.")
                break

            if not query:
                print("Please enter a query.\n")
                continue

            report = benchmark_like(query)

            print("\n--- Search Results ---")
            print("Matching papers returned:", report["result_count"])

            for number, paper in enumerate(report["results"], start=1):
                print(f"\n{number}. {paper['title']}")
                print("   Paper ID:", paper["paper_id"])
                print("   Year:", paper["publication_year"])
                print("   Venue:", paper["venue"])
                print("   Corpus version:", paper["corpus_version"])
                print("   DOI:", paper["doi"] or "Not available")

            print("\n--- Timing (SQL execution + fetch; connection excluded) ---")
            for number, duration in enumerate(report["timings_ms"], start=1):
                print(f"Run {number}: {duration:.3f} ms")

            print(f"Average: {report['average_ms']:.3f} ms")
            print(f"Median:  {report['median_ms']:.3f} ms")
            print(f"Min:     {report['minimum_ms']:.3f} ms")
            print(f"Max:     {report['maximum_ms']:.3f} ms\n")

        except ValueError as error:
            print(f"Invalid query: {error}\n")
        except mysql.connector.Error as error:
            print(f"MySQL error: {error}\n")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting LIKE baseline.")
            break


if __name__ == "__main__":
    main()
