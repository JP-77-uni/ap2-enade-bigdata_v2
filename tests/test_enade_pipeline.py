import json
import tempfile
import unittest
from pathlib import Path

import fitz

from src.collector.enade_pipeline import (
    classify_document,
    extract_questions,
    find_year,
    make_record,
)


class EnadePipelineTests(unittest.TestCase):
    def test_find_year(self):
        self.assertEqual(find_year("Prova ENADE 2024"), 2024)
        self.assertEqual(find_year("ENADE 2003"), None)

    def test_classify_document(self):
        self.assertEqual(classify_document("Caderno de prova"), "prova")
        self.assertEqual(classify_document("Gabarito oficial"), "gabarito")

    def test_record_metadata_and_hash(self):
        record = make_record(
            "QUESTÃO 1\nEnunciado de teste",
            {"modality": "regular", "year": 2024, "sha256": "abc"},
            1, 2, 2,
        )
        self.assertEqual(record["question_number"], 1)
        self.assertEqual(record["page_start"], 2)
        self.assertEqual(len(record["id"]), 64)
        self.assertIsNone(record["area"])

    def test_pdf_question_extraction(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prova.pdf"
            pdf = fitz.open()
            page = pdf.new_page()
            page.insert_text(
                (72, 72),
                "QUESTÃO 01\nTexto da primeira questão.\n\n"
                "QUESTÃO 02\nTexto da segunda questão.",
            )
            pdf.save(path)
            pdf.close()

            metadata = {
                "modality": "regular",
                "year": 2024,
                "document_type": "prova",
                "local_path": "data/pdfs/prova.pdf",
                "url": "https://example.org/prova.pdf",
                "sha256": "a" * 64,
            }
            records, pages = extract_questions(path, metadata)

            self.assertEqual(pages, 1)
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0]["question_number"], 1)
            self.assertEqual(records[1]["question_number"], 2)
            self.assertIn("primeira questão", records[0]["text"])
            self.assertIn("segunda questão", records[1]["text"])

    def test_pdf_without_question_markers_falls_back_to_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "relatorio.pdf"
            pdf = fitz.open()
            page = pdf.new_page()
            page.insert_text((72, 72), "Texto sem marcador de questão.")
            pdf.save(path)
            pdf.close()

            records, pages = extract_questions(path, {"sha256": "b" * 64})
            self.assertEqual(pages, 1)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["record_type"], "page")


if __name__ == "__main__":
    unittest.main()
