"""Reproduce a held-out TurkishOCR-Bench comparison with local, pinned data."""

import argparse
import hashlib
import json
import re
import tarfile
from pathlib import Path

from benchmarks.run import score_pages

METADATA_SHA256 = "c61461900bf4b5bbde24fd121bd064f5753df11d2819a728b4dd2f89870187be"
REVISION = "f4ea2052e8d67c406c40780210cad6cc5010ac6e"
MODELS = ("deepseek-ocr-2", "paddleocr-vl-1.6", "moganocr-tr")


def select_pages(records):
    selected = {}
    for category in ("resmi_eski", "resmi_yeni"):
        rows = sorted(
            (r for r in records if r["kategori"] == category), key=lambda r: r["id"]
        )
        if len(rows) < 25:
            raise ValueError(f"Insufficient {category} records")
        for row in rows[:25]:
            match = re.search(r"\bs\.(\d+)\b", row["kaynak"])
            if not match:
                raise ValueError(f"No source page for {row['id']}")
            key = (row["belge"], int(match[1]))
            if key in selected or key[1] < 1:
                raise ValueError(f"Invalid physical page {key}")
            selected[key] = row
    return selected


def compare(metadata: Path, archive: Path):
    raw = metadata.read_bytes()
    if hashlib.sha256(raw).hexdigest() != METADATA_SHA256:
        raise ValueError("Unexpected metadata revision")
    pages = select_pages([json.loads(line) for line in raw.splitlines()])
    refs = {key: row["dogru_metin"] for key, row in pages.items()}
    outputs = {name: {} for name in MODELS}
    wanted = {
        f"TurkishOCR-Bench-{REVISION}/model_ciktilari/{model}/{row['kategori']}/{row['id']}.md": (
            model,
            key,
        )
        for model in MODELS
        for key, row in pages.items()
    }
    # Stream known predictions only. Never unpack or execute upstream code.
    with tarfile.open(archive, "r|gz") as source:
        for entry in source:
            if entry.name in wanted:
                model, key = wanted[entry.name]
                if (
                    not entry.isfile()
                    or entry.size > 1_000_000
                    or key in outputs[model]
                ):
                    raise ValueError(f"Unexpected prediction {entry.name}")
                outputs[model][key] = source.extractfile(entry).read().decode("utf-8")
    for model, predictions in outputs.items():
        if not predictions:
            raise ValueError(f"Missing output directory for {model}")
        print(model, json.dumps(score_pages(refs, predictions)["totals"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    compare(args.metadata, args.archive)
