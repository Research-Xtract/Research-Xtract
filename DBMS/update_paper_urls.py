import os
import time
import requests

from db import get_connection

API_URL = "https://api.openalex.org/works"
BATCH_PAUSE_SECONDS = 0.12
MAX_RETRIES = 5
CORPUS_VERSIONS = (2, 3)


def get_openalex_work(session, paper_id, api_key=None):
    """Fetch one OpenAlex work, retrying temporary rate-limit/server errors."""
    params = {}
    if api_key:
        params["api_key"] = api_key

    url = f"{API_URL}/{paper_id}"

    for attempt in range(MAX_RETRIES):
        try:
            response = session.get(url, params=params, timeout=30)

            if response.status_code == 404:
                print(f"  Not found in OpenAlex: {paper_id}")
                return None

            if response.status_code == 429 or response.status_code >= 500:
                wait = min(2 ** attempt, 30)
                print(
                    f"  Temporary API response {response.status_code}; "
                    f"retrying in {wait}s..."
                )
                time.sleep(wait)
                continue

            response.raise_for_status()
            return response.json()

        except requests.RequestException as error:
            if attempt == MAX_RETRIES - 1:
                print(f"  Request failed for {paper_id}: {error}")
                return None

            wait = min(2 ** attempt, 30)
            print(f"  Request error; retrying in {wait}s...")
            time.sleep(wait)

    print(f"  Skipped after retries: {paper_id}")
    return None


def extract_urls(work):
    """Prefer best open-access location, then use primary location."""
    if not work:
        return None, None

    best_location = work.get("best_oa_location") or {}
    primary_location = work.get("primary_location") or {}

    paper_url = (
        best_location.get("landing_page_url")
        or primary_location.get("landing_page_url")
    )

    pdf_url = (
        best_location.get("pdf_url")
        or primary_location.get("pdf_url")
    )

    return paper_url or None, pdf_url or None


def main():
    api_key = os.getenv("OPENALEX_API_KEY")

    connection = None
    cursor = None
    updated = 0
    no_urls = 0
    failed = 0

    try:
        connection = get_connection()
        cursor = connection.cursor()

        placeholders = ", ".join(["%s"] * len(CORPUS_VERSIONS))
        cursor.execute(
            f"""
            SELECT paper_id
            FROM papers
            WHERE corpus_version IN ({placeholders})
            ORDER BY corpus_version, paper_id
            """,
            CORPUS_VERSIONS,
        )
        paper_ids = [row[0] for row in cursor.fetchall()]

        print(f"Found {len(paper_ids)} papers in corpus versions {CORPUS_VERSIONS}.")

        if not paper_ids:
            print("No papers found. Nothing to update.")
            return

        update_sql = """
            UPDATE papers
            SET paper_url = %s,
                pdf_url = %s
            WHERE paper_id = %s
              AND corpus_version IN (2, 3)
        """

        with requests.Session() as session:
            for index, paper_id in enumerate(paper_ids, start=1):
                work = get_openalex_work(session, paper_id, api_key)
                if work is None:
                    failed += 1
                    continue

                paper_url, pdf_url = extract_urls(work)

                cursor.execute(
                    update_sql,
                    (paper_url, pdf_url, paper_id),
                )
                updated += cursor.rowcount

                if not paper_url and not pdf_url:
                    no_urls += 1

                if index % 25 == 0 or index == len(paper_ids):
                    print(
                        f"Processed {index}/{len(paper_ids)} | "
                        f"updated: {updated} | no URLs: {no_urls} | "
                        f"failed: {failed}"
                    )

                time.sleep(BATCH_PAUSE_SECONDS)

        connection.commit()

        cursor.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(paper_url IS NOT NULL AND paper_url <> '') AS with_paper_url,
                SUM(pdf_url IS NOT NULL AND pdf_url <> '') AS with_pdf_url
            FROM papers
            WHERE corpus_version IN (2, 3)
            """
        )
        total, with_paper_url, with_pdf_url = cursor.fetchone()

        print("\nURL enrichment completed.")
        print(f"Rows updated: {updated}")
        print(f"API records with no URLs: {no_urls}")
        print(f"API requests failed: {failed}")
        print(f"Corpus papers: {total}")
        print(f"Papers with landing-page URL: {with_paper_url}")
        print(f"Papers with direct PDF URL: {with_pdf_url}")

    except Exception:
        if connection:
            connection.rollback()
        raise

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


if __name__ == "__main__":
    main()
