import json
import tempfile
import unittest
from pathlib import Path

import fitz

from src.collector.enade_pipeline import (
    classify_document,
    classify_source_role,
    extract_questions,
    find_year,
    infer_course,
    make_record,
)


class EnadePipelineTests(unittest.TestCase):
    def test_find_year(self):
        self.assertEqual(find_year("Prova ENADE 2024"), 2024)
        self.assertEqual(find_year("ENADE 2003"), None)

    def test_classify_document(self):
        self.assertEqual(classify_document("Caderno de prova"), "prova")
        self.assertEqual(classify_document("Gabarito oficial"), "gabarito")

    def test_classify_source_role_uses_official_url(self):
        self.assertEqual(
            classify_source_role(
                "03_CIE_COM_BACHAREL_BAIXA.pdf",
                "Ciência da Computação Prova Gabarito Padrão de resposta",
                "https://download.inep.gov.br/educacao_superior/enade/provas/2017/03_CIE_COM_BACHAREL_BAIXA.pdf",
            ),
            "exam",
        )
        self.assertEqual(
            classify_source_role(
                "2023_engenharia_da_computacao.pdf",
                "Padrão de resposta Padrão de resposta",
                "https://download.inep.gov.br/enade/padrao_resposta/2023_engenharia_da_computacao.pdf",
            ),
            "answer_standard",
        )
        self.assertEqual(
            classify_source_role(
                "2024_Computacao_MP.pdf",
                "Computação MP",
                "",
            ),
            "unknown",
        )

    def test_classify_source_role(self):
        cases = {
            "2024_Computacao_PV_5.pdf": "exam",
            "2024_Computacao_PV_ledor.pdf": "exam",
            "2026_computacao_PV_ampliada.pdf": "exam",
            "2026_computacao_PV_superampliada.pdf": "exam",
            "2021_GB_tecnologia.pdf": "answer_key",
            "GABARITO_COMPUTACAO.pdf": "answer_key",
            "PADRAO_DE_RESPOSTA_DE_COMPUTACAO.pdf": "answer_standard",
            "PADRÃO_DE_RESPOSTA.pdf": "answer_standard",
            "Pad_Resp_Ciencia_Computacao_bach.pdf": "answer_standard",
            "documento_sem_identificacao.pdf": "unknown",
        }

        for filename, expected in cases.items():
            with self.subTest(filename=filename):
                self.assertEqual(classify_source_role(filename), expected)

    def test_infer_course_from_official_description(self):
        self.assertEqual(
            infer_course("Prova de Sistemas de Informação 2024"),
            "Sistemas de Informação",
        )
        self.assertIsNone(infer_course("Documento sem curso identificável"))

    def test_infer_course_from_real_pdf_filenames(self):
        cases = {
            "2023_PV_engenharia_da_computacao.pdf": "Engenharia de Computação",
            "2026_ciencia_da_computacao_PV_1.pdf": "Ciência da Computação",
            "2019/engenharia_de_computacao.pdf": "Engenharia de Computação",
            "sistemas_de_informacao.pdf": "Sistemas de Informação",
            "23ad61dd_ENGENHARIA_COMPUTACAO.pdf": "Engenharia de Computação",
            "2026_analise_desenvolvimento_sistemas_PV_1.pdf": "Análise e Desenvolvimento de Sistemas",
            "2026_gestao_tecnologia_informacao_GB_1.pdf": "Gestão da Tecnologia da Informação",
            "2021_bacharelado_ciencia_computacao.pdf": "Ciência da Computação",
            "2021_licenciatura_ciencia_computacao.pdf": "Ciência da Computação",
            "2021_PV_bacharelado_sistema_informacao.pdf": "Sistemas de Informação",
            "2021_GB_bacharelado_sistema_informacao.pdf": "Sistemas de Informação",
            "2021_PV_tecnologia_redes_computadores.pdf": "Redes de Computadores",
            "tecnologia_em_redes_computadores.pdf": "Redes de Computadores",
            "TECNOLOGIA_REDES_COMPUTADORES.pdf": "Redes de Computadores",
        }
        for filename, expected in cases.items():
            with self.subTest(filename=filename):
                self.assertEqual(infer_course(filename), expected)

        self.assertIsNone(infer_course("2026_Computacao_PV_1.pdf"))
        self.assertIsNone(infer_course("COMPUTACAO.pdf"))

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
            self.assertEqual(records[0]["extraction_method"], "text")
            self.assertFalse(records[0]["has_visual_elements"])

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
