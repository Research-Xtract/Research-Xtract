import csv
import json
import re
from pathlib import Path
from collections import Counter

import requests


API_URL = "https://api.openalex.org/works"

TARGET_PAPERS = 20
PER_PAGE = 100
MAX_PAGES = 10

SEARCH_PHRASE = "information retrieval"


def reconstruct_abstract(inverted_index):
    """Reconstruct abstract using OpenAlex word positions."""

    if not inverted_index:
        return ""

    words_by_position = {}

    for word, positions in inverted_index.items():
        for position in positions:
            if position in words_by_position:
                if words_by_position[position] != word:
                    return ""

            words_by_position[position] = word

    if not words_by_position:
        return ""

    sorted_positions = sorted(words_by_position)

    if sorted_positions != list(range(sorted_positions[-1] + 1)):
        return ""

    return " ".join(
        words_by_position[position]
        for position in sorted_positions
    )


def normalize_doi(doi):
    """Normalize DOI before duplicate checking."""

    if not doi:
        return None

    doi = doi.strip().lower()

    doi = re.sub(
        r"^https?://(dx\\.)?doi\\.org/",
        "",
        doi
    )

    return doi or None


def normalize_text(value):
    """Normalize text for duplicate checking."""

    return re.sub(
        r"\\W+",
        " ",
        value.casefold()
    ).strip()


def clean_abstract(abstract):
    """Clean basic spacing issues without changing wording."""

    abstract = re.sub(r"\\s+", " ", abstract).strip()

    # Add a space after punctuation when the next character
    # is uppercase and no space is present.
    abstract = re.sub(
        r"([.!?])(?=[A-Z])",
        r"\\1 ",
        abstract
    )

    return abstract


def check_abstract_quality(title, abstract, venue):
    """Return quality problems that need to be rejected or reviewed."""

    flags = []
    words = abstract.split()

    if len(words) < 80:
        flags.append("Abstract shorter than 80 words")

    if not venue:
        flags.append("Publication venue missing")

    if not title:
        flags.append("Title missing")

    # Detect suspicious beginnings such as ND BUSINESSMAN.
    if len(words) >= 2:
        first = words[0]
        second = words[1]

        if (
            first.isupper()
            and 1 <= len(first) <= 3
            and second.isupper()
            and len(second) >= 4
        ):
            flags.append("Possible corrupted abstract beginning")

    return flags


def collect_papers():

    collected_papers = []

    seen_ids = set()
    seen_dois = set()
    seen_titles = set()

    rejected_records = []
    rejection_counts = Counter()

    total_fetched = 0
    duplicate_count = 0

    cursor = "*"

    print("Starting OpenAlex corpus collection...")
    print("Target papers:", TARGET_PAPERS)

    for page_number in range(1, MAX_PAGES + 1):

        print(f"\\nFetching page {page_number}...")

        parameters = {
            "search.title_and_abstract": SEARCH_PHRASE,

            "filter": (
                "type:article,"
                "has_abstract:true,"
                "language:en,"
                "primary_location.source.type:journal|conference"
            ),

            "per-page": PER_PAGE,
            "cursor": cursor,

            "select": (
                "id,doi,title,type,publication_year,authorships,"
                "primary_location,best_oa_location,"
                "abstract_inverted_index,open_access,keywords,topics,language"
            )
        }

        try:
            response = requests.get(
                API_URL,
                params=parameters,
                timeout=30
            )

            response.raise_for_status()
            data = response.json()

        except requests.exceptions.RequestException as error:
            print("OpenAlex request failed:", error)
            return collected_papers, rejected_records

        works = data.get("results", [])
        total_fetched += len(works)

        print("Records fetched on this page:", len(works))

        for work in works:

            paper_id = (work.get("id") or "").split("/")[-1]
            title = (work.get("title") or "").strip()
            doi = normalize_doi(work.get("doi"))
            year = work.get("publication_year")

            abstract = reconstruct_abstract(
                work.get("abstract_inverted_index")
            )
            abstract = clean_abstract(abstract)

            primary_location = work.get("primary_location") or {}
            best_oa_location = work.get("best_oa_location") or {}

            source = primary_location.get("source") or {}
            venue = source.get("display_name")
            source_type = source.get("type")

            # Prefer the best open-access location, then fall back
            # to the primary publication location.
            paper_url = (
                best_oa_location.get("landing_page_url")
                or primary_location.get("landing_page_url")
            )

            pdf_url = (
                best_oa_location.get("pdf_url")
                or primary_location.get("pdf_url")
            )

            authors = [
                item.get("author", {}).get("display_name")
                for item in work.get("authorships", [])
                if item.get("author", {}).get("display_name")
            ]

            # Confirm source and language.
            if (
                source_type not in ("journal", "conference")
                or work.get("language") != "en"
            ):
                continue

            # Basic record requirements.
            if not paper_id or not title or not abstract:
                rejection_counts["Missing essential data"] += 1
                continue

            # Check duplicates.
            title_key = (
                normalize_text(title),
                year,
                tuple(normalize_text(author) for author in authors)
            )

            if (
                paper_id in seen_ids
                or (doi and doi in seen_dois)
                or title_key in seen_titles
            ):
                duplicate_count += 1
                continue

            seen_ids.add(paper_id)

            if doi:
                seen_dois.add(doi)

            seen_titles.add(title_key)

            # Check abstract quality.
            flags = check_abstract_quality(
                title,
                abstract,
                venue
            )

            if flags:
                rejection_counts.update(flags)

                rejected_records.append({
                    "paper_id": paper_id,
                    "title": title,
                    "doi": doi or "",
                    "flags": "; ".join(flags),
                    "abstract_preview": abstract[:300]
                })

                continue

            keywords = [
                item.get("display_name")
                for item in work.get("keywords", [])
                if item.get("display_name")
            ]

            topics = [
                item.get("display_name")
                for item in work.get("topics", [])
                if item.get("display_name")
            ]

            search_text = " ".join([
                title,
                abstract,
                " ".join(keywords)
            ])

            paper = {
                "paper_id": paper_id,
                "doi": doi or "",
                "title": title,
                "abstract": abstract,
                "authors": json.dumps(
                    authors,
                    ensure_ascii=False
                ),
                "publication_year": year or "",
                "venue": venue or "",
                "keywords": json.dumps(
                    keywords,
                    ensure_ascii=False
                ),
                "topics": json.dumps(
                    topics,
                    ensure_ascii=False
                ),
                "open_access": (
                    work.get("open_access", {}).get("is_oa")
                ),
                "paper_url": paper_url or "",
                "pdf_url": pdf_url or "",
                "search_text": search_text
            }

            collected_papers.append(paper)

            if len(collected_papers) >= TARGET_PAPERS:
                break

        print("Approved papers collected:", len(collected_papers))

        if len(collected_papers) >= TARGET_PAPERS:
            break

        next_cursor = data.get("meta", {}).get("next_cursor")

        if not next_cursor or next_cursor == cursor:
            print("No more OpenAlex pages available.")
            break

        cursor = next_cursor

    # Create output directory.
    output_directory = Path(__file__).resolve().parent / "corpus"
    output_directory.mkdir(parents=True, exist_ok=True)

    # Save approved corpus.
    if collected_papers:
        csv_path = (
            output_directory /
            "openalex_information_retrieval_20.csv"
        )

        fieldnames = list(collected_papers[0].keys())

        with open(
            csv_path,
            "w",
            newline="",
            encoding="utf-8-sig"
        ) as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=fieldnames
            )

            writer.writeheader()
            writer.writerows(collected_papers)

        print("\\nApproved corpus saved:", csv_path)

    # Save rejected records for inspection.
    if rejected_records:
        review_path = (
            output_directory /
            "openalex_quality_review.csv"
        )

        with open(
            review_path,
            "w",
            newline="",
            encoding="utf-8-sig"
        ) as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=[
                    "paper_id",
                    "title",
                    "doi",
                    "flags",
                    "abstract_preview"
                ]
            )

            writer.writeheader()
            writer.writerows(rejected_records)

        print("Quality review file saved:", review_path)

    # Final summary.
    print("\\n========== COLLECTION SUMMARY ==========")
    print("Total records fetched:", total_fetched)
    print("Approved records:", len(collected_papers))
    print("Duplicate records skipped:", duplicate_count)

    print("Rejected records:", len(rejected_records))
    print("\\nRejection reasons:")

    for reason, count in rejection_counts.items():
        print(f"{reason}: {count}")

    if len(collected_papers) < TARGET_PAPERS:
        print("\\nWARNING: Target of 20 approved records not reached.")

    return collected_papers, rejected_records


if __name__ == "__main__":
    collect_papers()
