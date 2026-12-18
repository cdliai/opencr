import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from benchmarks.run import load_pages, score_pages


BENCHMARK = Path(__file__).resolve().parents[1] / "benchmarks"
FIXTURES = BENCHMARK / "fixtures"


class BenchmarkScoreTest(TestCase):
    def setUp(self):
        self.gold = load_pages(FIXTURES / "synthetic-gold.jsonl")
        self.hypotheses = load_pages(FIXTURES / "synthetic-hypotheses.jsonl")

    def test_hand_counted_turkish_controls(self):
        raw = score_pages(self.gold, self.hypotheses, normalization="raw")
        nfc = score_pages(self.gold, self.hypotheses)
        self.assertEqual(nfc["normalization"], "nfc")
        expected = [
            (18, 3, 0, 0, 0, 0),
            (13, 3, 1, 1, 1, 1),
            (16, 3, 6, 1, 6, 1),
            (9, 2, 9, 2, 9, 2),
            (10, 2, 2, 2, 2, 2),
            (15, 3, 2, 1, 0, 0),
            (12, 2, 1, 0, 1, 0),
        ]
        self.assertEqual(
            [
                (
                    nfc_page["reference_characters"],
                    nfc_page["reference_words"],
                    raw_page["character_edits"],
                    raw_page["word_edits"],
                    nfc_page["character_edits"],
                    nfc_page["word_edits"],
                )
                for raw_page, nfc_page in zip(raw["pages"], nfc["pages"], strict=True)
            ],
            expected,
        )
        self.assertEqual([page["page"] for page in nfc["pages"] if page["missing"]], [4])
        self.assertEqual(nfc["totals"]["missing_pages"], 1)
        self.assertEqual(nfc["totals"]["cer"], 19 / 93)
        self.assertEqual(nfc["totals"]["wer"], 6 / 18)
        self.assertEqual(raw["totals"]["cer"], 21 / 93)
        self.assertEqual(raw["totals"]["wer"], 7 / 18)

    def test_document_identity_and_order(self):
        gold = {("sample-b", 1): "Ilık", ("sample-a", 2): "İnce", ("sample-a", 1): "ışık"}
        hypothesis = {("sample-b", 1): "Ilık", ("sample-a", 1): "ışık"}
        report = score_pages(gold, hypothesis)
        self.assertEqual(
            [(row["document_id"], row["page"], row["missing"]) for row in report["pages"]],
            [("sample-a", 1, False), ("sample-a", 2, True), ("sample-b", 1, False)],
        )
        self.assertEqual(report["totals"]["character_edits"], 4)
        self.assertEqual(report["totals"]["word_edits"], 1)

    def test_empty_reference_and_explicit_blank_hypothesis(self):
        report = score_pages(
            {("fixture", 1): "", ("fixture", 2): "", ("fixture", 3): ""},
            {("fixture", 1): "ek", ("fixture", 2): ""},
        )
        self.assertEqual(report["totals"]["character_edits"], 2)
        self.assertEqual(report["totals"]["word_edits"], 1)
        self.assertIsNone(report["totals"]["cer"])
        self.assertIsNone(report["totals"]["wer"])
        self.assertEqual([row["missing"] for row in report["pages"]], [False, False, True])

    def test_empty_manifest_and_unexpected_pages_fail(self):
        with self.assertRaisesRegex(ValueError, "at least one page"):
            score_pages({}, {})
        with self.assertRaisesRegex(ValueError, "unexpected.*sample-b.*1"):
            score_pages({("sample-a", 1): "x"}, {("sample-b", 1): "x"})

    def test_loader_rejects_bad_records_and_duplicate_keys(self):
        line = '{"document_id":"sample","page":1,"text":"ışık"}'
        with TemporaryDirectory() as temp:
            path = Path(temp, "input.jsonl")
            for data, pattern in [
                (line + "\n" + line, "input.jsonl:2: duplicate"),
                ("[]", "input.jsonl:1: expected"),
                ("{", "input.jsonl:1: invalid JSON"),
                ('{"document_id":"sample","page":true,"text":"a"}', "positive integer"),
                ('{"document_id":"sample","page":0,"text":"a"}', "positive integer"),
                ('{"document_id":" ","page":1,"text":"a"}', "nonempty"),
                ('{"document_id":"sample","page":1,"text":null}', "text must be a string"),
            ]:
                with self.subTest(data=data):
                    path.write_text(data, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, pattern):
                        load_pages(path)

    def test_cli_output_and_validation_exit(self):
        command = [sys.executable, "-I", "-X", "utf8", "-B", str(BENCHMARK / "run.py")]
        valid = subprocess.run(
            [*command, str(FIXTURES / "synthetic-gold.jsonl"), str(FIXTURES / "synthetic-hypotheses.jsonl")],
            check=True, capture_output=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(json.loads(valid.stdout), score_pages(self.gold, self.hypotheses))
        self.assertEqual(valid.stderr, "")
        with TemporaryDirectory() as temp:
            invalid_path = Path(temp, "unexpected.jsonl")
            invalid_path.write_text('{"document_id":"extra","page":1,"text":""}\n', encoding="utf-8")
            invalid = subprocess.run(
                [*command, str(FIXTURES / "synthetic-gold.jsonl"), str(invalid_path)],
                check=False, capture_output=True, encoding="utf-8", timeout=10,
            )
        self.assertEqual(invalid.returncode, 2)
        self.assertEqual(invalid.stdout, "")
        self.assertRegex(invalid.stderr, "unexpected.*extra.*1")
        self.assertNotIn("Traceback", invalid.stderr)
