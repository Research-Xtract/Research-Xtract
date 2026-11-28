import json
from pathlib import Path

from db import get_connection

JSON_PATH = Path(__file__).resolve().parent / "fedagentshield_openalex.json"

def reconstruct_abstract(index):
    if not index:
        return ""
    words = [""] * (max(max(pos) for pos in index.values()) + 1)
    for word, positions in index.items():
        for pos in positions:
            words[pos] = word
    return " ".join(words)


def main():
    with open(JSON_PATH, encoding="utf-8") as f:
        work = json.load(f)

    paper_id = work["id"].split("/")[-1]
    doi = work.get("doi")
    title = work.get("title") or ""
    abstract = reconstruct_abstract(
        work.get("abstract_inverted_index") or {}
    )

    authors = [
        item["author"]["display_name"]
        for item in work.get("authorships", [])
    ]

    source = (work.get("primary_location") or {}).get("source") or {}
    venue = source.get("display_name") or ""

    keywords = [
        item["display_name"] for item in work.get("keywords", [])
    ]
    topics = [
        item["display_name"] for item in work.get("topics", [])
    ]

    best = work.get("best_oa_location") or {}
    primary = work.get("primary_location") or {}

    paper_url = (
        best.get("landing_page_url")
        or primary.get("landing_page_url")
        or doi
    )
    pdf_url = best.get("pdf_url") or primary.get("pdf_url")

    open_access = work.get("open_access") or {}
    is_oa = open_access.get("is_oa")

    search_text = " ".join([
        title,
        abstract,
        " ".join(authors),
        venue,
        " ".join(keywords),
        " ".join(topics),
    ])

    if not all([paper_id, title, abstract, venue]):
        raise ValueError("Required paper metadata is missing.")

    if len(abstract.split()) < 80:
        raise ValueError("Abstract is shorter than 80 words.")

    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            "SELECT COUNT(*) FROM papers WHERE paper_id=%s OR doi=%s",
            (paper_id, doi),
        )
        if cursor.fetchone()[0]:
            raise ValueError("Paper already exists. Import cancelled.")

        cursor.execute(
            "SELECT COALESCE(MAX(corpus_version), 0) FROM corpus_runs"
        )
        latest_version = cursor.fetchone()[0]

        if latest_version != 3:
            raise ValueError(
                f"Expected latest version 3, found {latest_version}."
            )

        connection.rollback()
        connection.start_transaction()

        cursor.execute("""
            INSERT INTO corpus_runs (
                source_name, topic_filter, target_count,
                fetched_count, stored_count, skipped_count,
                run_status, notes
            )
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, (
            "OpenAlex API",
            "FedAgentShield paper addition",
            1, 1, 0, 0, "running",
            "Single-paper addition using OpenAlex record."
        ))

        version = cursor.lastrowid

        cursor.execute("""
            INSERT INTO papers (
                paper_id, doi, title, abstract, authors,
                publication_year, venue, keywords, topics,
                open_access, search_text, corpus_version,
                paper_url, pdf_url
            )
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (
            paper_id,
            doi,
            title,
            abstract,
            json.dumps(authors, ensure_ascii=False),
            work.get("publication_year"),
            venue,
            json.dumps(keywords, ensure_ascii=False),
            json.dumps(topics, ensure_ascii=False),
            1 if is_oa is True else 0 if is_oa is False else None,
            search_text,
            version,
            paper_url,
            pdf_url,
        ))

        cursor.execute("""
            UPDATE corpus_runs
            SET stored_count=1,
                run_status='completed',
                completed_at=NOW()
            WHERE corpus_version=%s
        """, (version,))

        connection.commit()

        print("IMPORT SUCCESSFUL")
        print("Corpus version:", version)
        print("Paper ID:", paper_id)
        print("Title:", title)
        print("Abstract words:", len(abstract.split()))
        print("Landing page:", paper_url)
        print("PDF:", pdf_url)

    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    main()
