"""Score prerecorded page text against independent gold transcripts."""

import argparse
import json
import unicodedata
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal, TypedDict


PageKey = tuple[str, int]
Normalization = Literal["raw", "nfc"]


class Counts(TypedDict):
    reference_characters: int
    reference_words: int
    character_edits: int
    word_edits: int


class PageScore(Counts):
    document_id: str
    page: int
    missing: bool


class Totals(Counts):
    reference_pages: int
    missing_pages: int
    cer: float | None
    wer: float | None


class ScoreReport(TypedDict):
    normalization: Normalization
    pages: list[PageScore]
    totals: Totals


def load_pages(path: Path) -> dict[PageKey, str]:
    """Read UTF-8 JSONL without silently overwriting repeated pages."""
    pages: dict[PageKey, str] = {}
    with path.open(encoding="utf-8-sig") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            location = f"{path}:{line_number}"
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"{location}: invalid JSON ({error.msg})") from error
            if not isinstance(row, dict):
                raise ValueError(f"{location}: expected a JSON object")
            document_id, page, text = row.get("document_id"), row.get("page"), row.get("text")
            if not isinstance(document_id, str) or not document_id.strip():
                raise ValueError(f"{location}: document_id must be a nonempty string")
            if not isinstance(page, int) or isinstance(page, bool) or page < 1:
                raise ValueError(f"{location}: page must be a positive integer")
            if not isinstance(text, str):
                raise ValueError(f"{location}: text must be a string")
            key = (document_id, page)
            if key in pages:
                raise ValueError(f"{location}: duplicate page {key!r}")
            pages[key] = text
    return pages


def _edit_distance(left: Sequence[str], right: Sequence[str]) -> int:
    if left == right:
        return 0
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for i, expected in enumerate(left, 1):
        current = [i]
        for j, actual in enumerate(right, 1):
            current.append(min(
                previous[j] + 1,
                current[j - 1] + 1,
                previous[j - 1] + (expected != actual),
            ))
        previous = current
    return previous[-1]


def score_pages(
    references: Mapping[PageKey, str],
    hypotheses: Mapping[PageKey, str],
    *,
    normalization: Normalization = "nfc",
) -> ScoreReport:
    """Compute edit counts per page and micro-averaged CER and WER."""
    if not references:
        raise ValueError("reference must contain at least one page")
    if normalization not in ("raw", "nfc"):
        raise ValueError(f"unknown normalization: {normalization!r}")
    unexpected = hypotheses.keys() - references.keys()
    if unexpected:
        raise ValueError(f"{len(unexpected)} unexpected hypothesis page(s); first: {min(unexpected)!r}")

    pages: list[PageScore] = []
    for document_id, page in sorted(references):
        key = (document_id, page)
        reference, hypothesis = references[key], hypotheses.get(key, "")
        if normalization == "nfc":
            reference = unicodedata.normalize("NFC", reference)
            hypothesis = unicodedata.normalize("NFC", hypothesis)
        reference_words = reference.split()
        pages.append({
            "document_id": document_id,
            "page": page,
            "missing": key not in hypotheses,
            "reference_characters": len(reference),
            "reference_words": len(reference_words),
            "character_edits": _edit_distance(reference, hypothesis),
            "word_edits": _edit_distance(reference_words, hypothesis.split()),
        })

    characters = sum(row["reference_characters"] for row in pages)
    words = sum(row["reference_words"] for row in pages)
    character_edits = sum(row["character_edits"] for row in pages)
    word_edits = sum(row["word_edits"] for row in pages)
    return {
        "normalization": normalization,
        "pages": pages,
        "totals": {
            "reference_pages": len(pages),
            "missing_pages": sum(row["missing"] for row in pages),
            "reference_characters": characters,
            "reference_words": words,
            "character_edits": character_edits,
            "word_edits": word_edits,
            "cer": character_edits / characters if characters else None,
            "wer": word_edits / words if words else None,
        },
    }


def main(argv: Sequence[str] | None = None) -> None:
    """Write a score report as JSON to standard output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("references", type=Path, help="reviewed reference pages as JSONL")
    parser.add_argument("hypotheses", type=Path, help="prerecorded hypothesis pages as JSONL")
    parser.add_argument("--normalization", choices=("raw", "nfc"), default="nfc")
    args = parser.parse_args(argv)
    try:
        report = score_pages(
            load_pages(args.references),
            load_pages(args.hypotheses),
            normalization=args.normalization,
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
