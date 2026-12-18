"""Shared physical-page checks for all training exports. Originals stay in run storage."""

import json
import re
from collections import Counter
from dataclasses import dataclass, field

from ocr_pipeline.services.output_writer import PAGE_BREAK
from ocr_pipeline.services.output_validator import OutputValidator


HARD_FLAGS = {
    "model_artifact",
    "foreign_script_contamination",
    "extreme_repetition",
    "model_token_leak",
    "severe_repetition",
}
MODEL_TOKEN = re.compile(r"<\|/?(?:[a-z_]+)\|>", re.I)


def exclusion_reason(meta: dict, text: str) -> str | None:
    status = meta.get("status", meta.get("validation_status"))
    if status and status not in ("warn", "pass"):
        return status
    if not text.strip():
        return "empty"
    flags = meta.get("quality_flags") or []
    if isinstance(flags, str):
        try:
            flags = json.loads(flags)
        except ValueError:
            return "invalid_flags"
    if not isinstance(flags, list) or not all(isinstance(f, str) for f in flags):
        return "invalid_flags"
    blocked = sorted(HARD_FLAGS.intersection(flags))
    if blocked:
        return blocked[0]
    if MODEL_TOKEN.search(text):
        return "model_token_leak"
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if 1 - len(set(lines)) / len(lines) > OutputValidator.MAX_REPETITION_RATIO_FAIL:
        return "extreme_repetition"
    return None


@dataclass
class ExportQuality:
    included: int = 0
    excluded: int = 0
    reasons: Counter = field(default_factory=Counter)
    review: list[dict] = field(default_factory=list)

    def summary(self):
        return {
            "included_pages": self.included,
            "excluded_pages": self.excluded,
            "reasons": dict(self.reasons),
            "review": self.review,
        }

    def select(
        self, document_id: str, total: int, metadata: list[dict], raw: str, clean: str
    ) -> dict[int, tuple[str, str]]:
        """Never guess where a missing slot belongs. Keep IDs one-based."""
        raw_slots, clean_slots = raw.split(PAGE_BREAK), clean.split(PAGE_BREAK)
        indices = [row.get("page_num") for row in metadata]
        if (
            total < 1
            or len(raw_slots) != total
            or len(clean_slots) != total
            or len(indices) != total
            or set(indices) != set(range(1, total + 1))
        ):
            self.review.append(
                {
                    "document_id": document_id,
                    "reason": "page_mismatch",
                    "expected": total,
                    "raw": len(raw_slots),
                    "clean": len(clean_slots),
                    "metadata": len(indices),
                }
            )
            self.excluded += max(0, total)
            self.reasons["page_mismatch"] += max(0, total)
            return {}

        selected = {}
        for meta in metadata:
            number = meta["page_num"]
            original, text = raw_slots[number - 1], clean_slots[number - 1]
            reason = exclusion_reason(meta, text)
            if reason is None and MODEL_TOKEN.search(original):
                reason = "model_token_leak"
            if reason:
                self.excluded += 1
                self.reasons[reason] += 1
                self.review.append(
                    {"document_id": document_id, "page": number, "reason": reason}
                )
            else:
                self.included += 1
                selected[number] = (original, text)
        return selected


def document_text(pages: dict[int, tuple[str, str]], total: int) -> tuple[str, str]:
    """Preserve physical positions with empty slots in both document views."""
    slots = [pages.get(i, ("", "")) for i in range(1, total + 1)]
    return PAGE_BREAK.join(p[0] for p in slots), PAGE_BREAK.join(p[1] for p in slots)
