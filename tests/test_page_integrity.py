import asyncio
import json
from unittest.mock import AsyncMock, Mock

import pyarrow.parquet as pq
import pymupdf
import pytest

from ocr_pipeline.config import settings
from ocr_pipeline.services.batch_processor import BatchProcessor
from ocr_pipeline.services.dataset_exporter import DatasetExporter, DocumentExport
from ocr_pipeline.services.export_quality import ExportQuality, exclusion_reason
from ocr_pipeline.services.ocr_pair_exporter import OCRPairExporter
from ocr_pipeline.services.output_writer import OutputWriter, PAGE_BREAK
from ocr_pipeline.services.run_storage import RunStorage
from ocr_pipeline.services.text_bundle_exporter import TextBundleExporter
from tests.test_ocr_pair_exporter import FakeRenderer
from tests.test_output_writer import build_document, build_page, build_script


@pytest.mark.parametrize("corrupt", [False, True])
def test_physical_alignment_and_quarantine_across_exports(tmp_path, corrupt):
    storage = RunStorage(output_root=tmp_path, runs_root=tmp_path / "runs")
    storage.ensure_run_dirs("r")
    doc = build_document()
    doc.total_pages = 3
    doc.pages = [build_page(i) for i in (1, 2, 3)]
    doc.pages[1].validation_status = "fail"
    paths = storage.artifact_paths("r", "book", doc.filename)
    paths.source_pdf.write_bytes(b"%PDF-1.4")
    texts = ["first", "EXCLUDED", "third"]
    writer = OutputWriter()
    with pytest.raises(ValueError):
        writer.write_all(paths, texts, texts[:2], doc.pages, [build_script()] * 3, doc)
    writer.write_all(paths, texts, texts, doc.pages, [build_script()] * 3, doc)
    if corrupt:
        paths.clean_txt.write_text(PAGE_BREAK.join(texts[::2]), encoding="utf8")
    rows = [{"page_num": p.page_num, "status": p.validation_status} for p in doc.pages]
    args = dict(
        run={"id": "r"},
        documents=[
            dict(
                status="completed",
                document_id="book",
                total_pages=3,
                document_filename="book.pdf",
                artifact_raw_txt=str(paths.raw_txt),
                artifact_clean_txt=str(paths.clean_txt),
                artifact_source_pdf=str(paths.source_pdf),
            )
        ],
        pages_by_document={"book": rows},
        catalog_by_document={},
    )
    dataset = DatasetExporter(tmp_path / "dataset").export_run(
        "r",
        [
            DocumentExport(
                document_id="book",
                metadata=doc,
                artifact_paths=paths,
                catalog_metadata={},
            )
        ],
    )
    bundle = TextBundleExporter(tmp_path / "text").export_run(**args)
    pairs = OCRPairExporter(tmp_path / "pairs", FakeRenderer()).export_run(**args)
    ids = [] if corrupt else [1, 3]
    for result in [dataset, bundle, pairs]:
        report = json.loads((result.export_dir / "manifest.json").read_text())[
            "quality"
        ]
        assert result.pages_count == report["included_pages"] == len(ids)
        assert report["reasons"] == ({"page_mismatch": 3} if corrupt else {"fail": 1})
    pages = pq.read_table(dataset.pages_parquet).to_pylist()
    assert [p["page_number"] for p in pages] == ids
    assert [
        json.loads(line)["page"]
        for line in (bundle.export_dir / "pages.jsonl").read_text().splitlines()
    ] == ids
    assert (
        sorted(
            json.loads(line)["page"]
            for file in pairs.export_dir.glob("*.jsonl")
            for line in file.read_text().splitlines()
        )
        == ids
    )
    assert "EXCLUDED" in paths.raw_txt.read_text()
    assert not (pairs.export_dir / "images/book_page_0002.png").exists()
    if not corrupt:
        row = pq.read_table(dataset.documents_parquet).to_pylist()[0]
        assert (
            row["raw_text"]
            == row["clean_text"]
            == PAGE_BREAK.join(["first", "", "third"])
        )
        assert "EXCLUDED" not in row["markdown"]
        for file in bundle.export_dir.rglob("*.txt"):
            assert "EXCLUDED" not in file.read_text()


def test_ambiguous_metadata_and_unsafe_content():
    q = ExportQuality()
    text = PAGE_BREAK.join(["one", "two"])
    assert not q.select("doc", 2, [{"page_num": 1}] * 2, text, text)
    assert not q.select("doc", 1, [{"page_num": 1}], text, text)
    assert (
        exclusion_reason({"quality_flags": '["model_artifact"]'}, "a")
        == "model_artifact"
    )
    assert exclusion_reason({"status": "warn"}, "Türkçe 中文") is None
    assert exclusion_reason({}, "a <|det|>") == "model_token_leak"
    assert exclusion_reason({}, "line\n" * 10) == "extreme_repetition"
    assert exclusion_reason({}, "") == "empty"


@pytest.mark.asyncio
async def test_embedded_and_scanned_pages_choose_separate_routes(tmp_path, monkeypatch):
    path = tmp_path / "mixed.pdf"
    sentence = "Ankara ve Istanbul arsivleri bu belgede birlikte ele aliniyor."
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((30, 60), sentence)
        pix = pdf[0].get_pixmap()
        page = pdf.new_page()
        page.insert_image(page.rect, pixmap=pix)
        pdf.save(path)
    processor = BatchProcessor(AsyncMock())
    processor.renderer.render_page = Mock(return_value=object())
    processor.extract_with_retry = AsyncMock(
        return_value=(sentence, sentence, 1, "markdown")
    )
    monkeypatch.setattr(settings, "prefer_embedded_text", True)
    profiles = processor.analyzer.analyze_document(path)
    for profile, mode in zip(profiles, ("embedded_pdf_text", "markdown"), strict=True):
        result = await processor._process_page(
            "r", "d", "mixed.pdf", path, profile, 2, asyncio.Semaphore(1)
        )
        assert result[2].extraction_mode == mode
        assert result[2].validation_status == "pass"
    processor.renderer.render_page.assert_called_once()
    processor.extract_with_retry.assert_awaited_once()
    monkeypatch.setattr(settings, "prefer_embedded_text", False)
    assert processor._embedded_text(profiles[0]) is None
    monkeypatch.setattr(settings, "prefer_embedded_text", True)
    profiles[0].embedded_text += "\ufffd"
    assert processor._embedded_text(profiles[0]) is None


def test_gazette_selection_is_balanced_and_rejects_duplicate_pages():
    from benchmarks.gazette import select_pages

    rows = [
        dict(kategori=category, id=f"rg_{i:03d}", belge=category, kaynak=f"s.{i}")
        for category in ("resmi_yeni", "resmi_eski")
        for i in range(26, 0, -1)
    ]
    assert set(select_pages(rows)) == {
        (c, i) for c in ("resmi_yeni", "resmi_eski") for i in range(1, 26)
    }
    rows[-1]["kaynak"] = "s.2"
    with pytest.raises(ValueError, match="physical page"):
        select_pages(rows)
