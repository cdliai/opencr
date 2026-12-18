import hashlib
import json
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from ocr_pipeline.models.metadata import DocumentMetadata
from ocr_pipeline.services.export_quality import ExportQuality, document_text
from ocr_pipeline.services.run_storage import ArtifactPaths


PROJECT_METADATA = {
    "project": "opencr",
    "generator": "OpenCR",
    "organization": "cdli.ai",
    "organization_url": "https://cdli.ai",
}


@dataclass
class DatasetExportResult:
    export_id: str
    export_dir: Path
    pages_parquet: Path
    documents_parquet: Path
    manifest: Path
    bundle: Path
    documents_count: int
    pages_count: int


@dataclass
class DocumentExport:
    metadata: DocumentMetadata
    document_id: str
    artifact_paths: ArtifactPaths
    catalog_metadata: dict = field(default_factory=dict)


class DatasetExporter:
    """Exports OCR outputs into a Parquet bundle for training and analysis."""

    def __init__(self, dataset_dir: Path):
        self.dataset_dir = dataset_dir

    @staticmethod
    def _split_name(stable_key: str) -> str:
        bucket = (
            int(hashlib.sha256(stable_key.encode("utf-8")).hexdigest()[:8], 16) % 100
        )
        if bucket < 90:
            return "train"
        if bucket < 95:
            return "validation"
        return "test"

    @staticmethod
    def _language_list(value) -> list[str]:
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if not value:
            return []
        return [part.strip() for part in str(value).split(",") if part.strip()]

    @staticmethod
    def _text_sha256(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def export_run(
        self,
        run_id: str,
        documents: list[DocumentExport],
    ) -> DatasetExportResult:
        export_id = f"run-{run_id}"
        self.dataset_dir.mkdir(parents=True, exist_ok=True)

        page_rows: list[dict] = []
        document_rows: list[dict] = []

        quality = ExportQuality()
        for entry in documents:
            doc_meta = entry.metadata
            catalog = entry.catalog_metadata or {}
            paths = entry.artifact_paths
            raw_text = (
                paths.raw_txt.read_text(encoding="utf-8")
                if paths.raw_txt.exists()
                else ""
            )
            clean_text = (
                paths.clean_txt.read_text(encoding="utf-8")
                if paths.clean_txt.exists()
                else ""
            )
            markdown_text = (
                paths.markdown.read_text(encoding="utf-8")
                if paths.markdown.exists()
                else ""
            )
            selected = quality.select(entry.document_id, doc_meta.total_pages,
                                      [vars(m) for m in doc_meta.pages], raw_text, clean_text)
            if not selected:
                continue
            if len(selected) != doc_meta.total_pages:
                raw_text, clean_text = document_text(selected, doc_meta.total_pages)
                # The original Markdown still contains quarantined pages.
                markdown_text = ""
            split = self._split_name(doc_meta.file_sha256)
            for page_meta in doc_meta.pages:
                if page_meta.page_num not in selected:
                    continue
                page_raw_text, page_clean_text = selected[page_meta.page_num]
                page_id = f"{entry.document_id}_page_{page_meta.page_num:04d}"
                page_rows.append(
                    {
                        "dataset_export_id": export_id,
                        "run_id": run_id,
                        "page_id": page_id,
                        "document_id": entry.document_id,
                        "document_name": doc_meta.filename,
                        "title": catalog.get("display_title")
                        or catalog.get("title")
                        or doc_meta.pdf_title,
                        "group_path": catalog.get("group_path"),
                        "author": catalog.get("author") or doc_meta.pdf_author,
                        "work": catalog.get("work"),
                        "book": catalog.get("book"),
                        "document_date_label": catalog.get("document_date_label"),
                        "document_date_precision": catalog.get(
                            "document_date_precision"
                        ),
                        "language": self._language_list(catalog.get("language"))
                        or page_meta.detected_languages,
                        "script": catalog.get("script") or page_meta.primary_script,
                        "license": catalog.get("license"),
                        "source_citation": catalog.get("source_citation"),
                        "page_number": page_meta.page_num,
                        "source_pdf_sha256": doc_meta.file_sha256,
                        "raw_text": page_raw_text,
                        "clean_text": page_clean_text,
                        "raw_text_sha256": self._text_sha256(page_raw_text),
                        "clean_text_sha256": self._text_sha256(page_clean_text),
                        "validation_status": page_meta.validation_status,
                        "extraction_mode": page_meta.extraction_mode,
                        "validation_issues": page_meta.validation_issues,
                        "script_direction": page_meta.script_direction,
                        "primary_script": page_meta.primary_script,
                        "detected_languages": page_meta.detected_languages,
                        "token_count_cl100k": page_meta.token_count_cl100k,
                        "text_length_chars": page_meta.text_length_chars,
                        "text_length_words": page_meta.text_length_words,
                        "dpi_used": page_meta.dpi_used,
                        "has_embedded_text": page_meta.has_embedded_text,
                        "is_image_only": page_meta.is_image_only,
                        "pipeline_version": doc_meta.pipeline_version,
                        "model_used": doc_meta.model_used,
                        "split": split,
                    }
                )

            document_rows.append(
                {
                    "dataset_export_id": export_id,
                    "run_id": run_id,
                    "document_id": entry.document_id,
                    "document_name": doc_meta.filename,
                    "title": catalog.get("display_title")
                    or catalog.get("title")
                    or doc_meta.pdf_title,
                    "group_path": catalog.get("group_path"),
                    "author": catalog.get("author") or doc_meta.pdf_author,
                    "work": catalog.get("work"),
                    "book": catalog.get("book"),
                    "document_date_label": catalog.get("document_date_label"),
                    "document_date_precision": catalog.get("document_date_precision"),
                    "language": self._language_list(catalog.get("language"))
                    or doc_meta.languages_detected,
                    "script": catalog.get("script") or doc_meta.dominant_script,
                    "license": catalog.get("license"),
                    "source_citation": catalog.get("source_citation"),
                    "notes": catalog.get("notes"),
                    "source_pdf_sha256": doc_meta.file_sha256,
                    "page_count": doc_meta.total_pages,
                    "raw_text": raw_text,
                    "clean_text": clean_text,
                    "raw_text_sha256": self._text_sha256(raw_text),
                    "clean_text_sha256": self._text_sha256(clean_text),
                    "markdown": markdown_text,
                    "pages_pass": doc_meta.pages_pass,
                    "pages_warn": doc_meta.pages_warn,
                    "pages_fail": doc_meta.pages_fail,
                    "pages_empty": doc_meta.pages_empty,
                    "dominant_script": doc_meta.dominant_script,
                    "dominant_direction": doc_meta.dominant_direction,
                    "languages_detected": doc_meta.languages_detected,
                    "total_tokens_cl100k": doc_meta.total_tokens_cl100k,
                    "pipeline_version": doc_meta.pipeline_version,
                    "model_used": doc_meta.model_used,
                    "split": split,
                }
            )

        pages_parquet = self.dataset_dir / "pages.parquet"
        documents_parquet = self.dataset_dir / "documents.parquet"
        manifest = self.dataset_dir / "manifest.json"
        bundle = self.dataset_dir / "bundle.zip"

        pq.write_table(pa.Table.from_pylist(page_rows), pages_parquet)
        pq.write_table(pa.Table.from_pylist(document_rows), documents_parquet)

        manifest_payload = {
            "export_id": export_id,
            "quality": quality.summary(),
            "run_id": run_id,
            "created_by": PROJECT_METADATA,
            "documents_count": len(document_rows),
            "pages_count": len(page_rows),
            "artifacts": {
                "pages_parquet": pages_parquet.name,
                "documents_parquet": documents_parquet.name,
            },
            "schema_version": 2,
            "split_strategy": {
                "method": "sha256_bucket",
                "ratios": {"train": 0.90, "validation": 0.05, "test": 0.05},
            },
            "columns": {
                "pages": list(page_rows[0].keys()) if page_rows else [],
                "documents": list(document_rows[0].keys()) if document_rows else [],
            },
            "documents": [asdict(entry.metadata) for entry in documents],
        }
        manifest.write_text(
            json.dumps(manifest_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(pages_parquet, arcname=pages_parquet.name)
            archive.write(documents_parquet, arcname=documents_parquet.name)
            archive.write(manifest, arcname=manifest.name)

        return DatasetExportResult(
            export_id=export_id,
            export_dir=self.dataset_dir,
            pages_parquet=pages_parquet,
            documents_parquet=documents_parquet,
            manifest=manifest,
            bundle=bundle,
            documents_count=len(document_rows),
            pages_count=len(page_rows),
        )
