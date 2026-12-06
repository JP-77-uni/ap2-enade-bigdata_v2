#!/usr/bin/env python3
import argparse
import hashlib
import json
import logging
import re
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse, unquote

import fitz
import requests
try:
    import pytesseract
    from PIL import Image
except ImportError:
    pytesseract = None
    Image = None
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]
PDF_DIR = ROOT / "data" / "pdfs"
OUT_DIR = ROOT / "data" / "processed"
METRICS_DIR = ROOT / "metricas"

SOURCES = {
    "regular": (
        "https://www.gov.br/inep/pt-br/areas-de-atuacao/"
        "avaliacao-e-exames-educacionais/enade/provas-e-gabaritos"
    ),
    "licenciaturas": (
        "https://www.gov.br/inep/pt-br/areas-de-atuacao/"
        "avaliacao-e-exames-educacionais/enade-das-licenciaturas/"
        "provas-e-gabaritos"
    ),
}

HEADERS = {
    "User-Agent": "ENADE-BigData-Academic-Collector/1.0 "
                  "(educational research; contact: project repository)"
}
LOG = logging.getLogger("enade")


def now():
    return datetime.now(timezone.utc).isoformat()


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_name(value):
    value = unquote(value)
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value)
    return value.strip("._")[:150] or "documento"


def find_year(text):
    matches = re.findall(r"\b(20(?:0[4-9]|1\d|2[0-6]))\b", text or "")
    return int(matches[0]) if matches else None


def classify_document(text):
    value = (text or "").lower()
    if any(word in value for word in ("gabarito", "resposta", "padrão de resposta")):
        return "gabarito"
    if any(word in value for word in ("prova", "caderno", "questões", "questoes")):
        return "prova"
    if "relatório" in value or "relatorio" in value:
        return "relatorio"
    return "outro"



def classify_source_role(filename, description="", url=""):
    """
    Classifica a finalidade do PDF por indicadores específicos.
    Marcadores PV/GB do arquivo prevalecem sobre diretórios genéricos.
    """
    def normalize(value):
        value = unicodedata.normalize("NFKD", str(value or "").lower())
        value = "".join(
            char for char in value
            if not unicodedata.combining(char)
        )
        return re.sub(r"[^a-z0-9]+", "_", value).strip("_")

    name = normalize(Path(str(filename or "")).name)
    description_text = normalize(description)
    url_path = str(url or "").split("?", 1)[0].lower()
    url_segments = [
        normalize(part)
        for part in url_path.rstrip("/").split("/")
        if part
    ]

    # Padrões de resposta: identificadores específicos.
    if any(term in name for term in (
        "padrao_de_resposta",
        "padrao_resposta",
        "pad_resp",
        "padrao_de_resp",
    )):
        return "answer_standard"

    if "pr" in name.split("_"):
        return "answer_standard"

    if "padrao_resposta" in url_segments or "padrao_de_resposta" in url_segments:
        return "answer_standard"

    if description_text.startswith("padrao_de_resposta"):
        return "answer_standard"

    # Marcadores do próprio arquivo têm prioridade sobre diretórios.
    if re.search(r"(^|_)gb($|_)", name):
        return "answer_key"

    if "gabarito" in name or re.search(r"(^|_)gab(_|$)", name):
        return "answer_key"

    if re.search(r"(^|_)pv($|_)", name):
        return "exam"

    # Diretórios exclusivos, sem confundir a pasta combinada
    # "provas_e_gabaritos" com uma pasta de gabaritos.
    if "gabaritos" in url_segments or "gabarito" in url_segments:
        return "answer_key"

    if "provas" in url_segments:
        return "exam"

    if description_text.startswith("gabarito"):
        return "answer_key"

    if description_text.startswith("prova_prova"):
        return "exam"

    # Mapa de prova não é prova nem gabarito.
    return "unknown"



def infer_course(text):
    value = unicodedata.normalize("NFKD", str(text or "").lower())
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = re.sub(r"[^a-z0-9]+", " ", value).strip()
    patterns = {
        "Sistemas de Informação": ("sistemas de informacao", "sistema de informacao", "sistemas informacao", "sistema informacao"),
        "Ciência da Computação": ("ciencia da computacao", "ciencia computacao", "computacao bacharelado"),
        "Engenharia de Computação": ("engenharia de computacao", "engenharia da computacao", "engenharia computacao"),
        "Engenharia de Software": ("engenharia de software",),
        "Análise e Desenvolvimento de Sistemas": ("analise e desenvolvimento de sistemas", "analise desenvolvimento sistemas"),
        "Redes de Computadores": ("redes de computadores", "redes computadores", "tecnologia redes computadores", "tecnologia em redes computadores"),
        "Gestão da Tecnologia da Informação": ("gestao da tecnologia da informacao", "gestao tecnologia informacao", "gestao de ti"),
    }
    for course, terms in patterns.items():
        if any(term in value for term in terms):
            return course
    return None


def extract_page_text(page):
    text = page.get_text("text", sort=True)
    method = "text"
    if len(text.strip()) < 30 and pytesseract is not None and Image is not None:
        try:
            pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
            ocr_text = pytesseract.image_to_string(image, lang="por+eng")
            if len(ocr_text.strip()) > len(text.strip()):
                text = ocr_text
                method = "ocr"
        except Exception as exc:
            LOG.warning("OCR indisponível na página %s: %s", page.number + 1, exc)
    return text, method

def fetch_page(session, url):
    response = session.get(url, timeout=45)
    response.raise_for_status()
    return BeautifulSoup(response.content, "html.parser")


def discover_pdfs(session):
    found = {}

    for modality, base_url in SOURCES.items():
        LOG.info("Consultando página oficial: %s", base_url)
        base_soup = fetch_page(session, base_url)

        year_pages = {base_url: None}

        for anchor in base_soup.select("a[href]"):
            label = " ".join(anchor.get_text(" ", strip=True).split())
            year = find_year(label)
            if not year:
                continue

            href = urljoin(base_url, anchor.get("href", ""))
            parsed = urlparse(href)

            if parsed.netloc and not parsed.netloc.endswith("gov.br"):
                continue

            if parsed.path.lower().endswith(".pdf"):
                continue

            if href.rstrip("/") == base_url.rstrip("/") or not parsed.path.rstrip("/").endswith(str(year)):
                href = urljoin(base_url.rstrip("/") + "/", str(year))

            year_pages[href] = year

        LOG.info("Páginas anuais identificadas: %s", len(year_pages) - 1)

        for page_url, page_year in year_pages.items():
            try:
                soup = base_soup if page_url == base_url else fetch_page(session, page_url)
            except Exception as exc:
                LOG.warning("Não foi possível consultar %s: %s", page_url, exc)
                continue

            for anchor in soup.select("a[href]"):
                href = urljoin(page_url, anchor.get("href", ""))
                parsed = urlparse(href)

                if not parsed.path.lower().endswith(".pdf"):
                    continue

                label = " ".join(anchor.get_text(" ", strip=True).split())
                parent = anchor.parent
                context = (
                    " ".join(parent.get_text(" ", strip=True).split())
                    if parent else ""
                )
                description = " ".join(filter(None, (label, context, href)))

                year = find_year(description) or page_year
                for ancestor in anchor.parents:
                    if getattr(ancestor, "name", None) in ("li", "tr", "section", "article"):
                        year = find_year(ancestor.get_text(" ", strip=True)) or year
                        if year:
                            break

                original_name = Path(parsed.path).name or "documento.pdf"
                suffix = hashlib.sha1(href.encode("utf-8")).hexdigest()[:8]
                filename = safe_name(f"{suffix}_{original_name}")

                inferred_course = infer_course(
                    " ".join((description, original_name, href))
                )

                found[href] = {
                    "source_url": page_url,
                    "url": href,
                    "filename": filename,
                    "modality": modality,
                    "year": year,
                    "document_type": classify_document(description),
                    "source_role": classify_source_role(
                        original_name,
                        description=description,
                        url=href,
                    ),
                    "description": description[:1000],
                    "course": inferred_course,
                    "area": "Computação" if inferred_course else None,
                }

    LOG.info("Total de PDFs identificados: %s", len(found))
    return list(found.values())


def collect():
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update(HEADERS)

    custom_ca = ROOT / "secrets" / "inep-certs" / "ca-bundle.pem"
    if custom_ca.exists():
        session.verify = str(custom_ca)
    else:
        session.verify = True

    documents = discover_pdfs(session)
    manifest_path = OUT_DIR / "manifest.json"
    previous = {}
    if manifest_path.exists():
        previous = {
            item["url"]: item
            for item in json.loads(manifest_path.read_text(encoding="utf-8"))
        }

    results = []
    for item in documents:
        filename = f'{item["modality"]}_{item["year"] or "sem-ano"}_{item["filename"]}'
        target = PDF_DIR / safe_name(filename)
        item["local_path"] = str(target.relative_to(ROOT))
        item["collected_at"] = now()

        if target.exists() and target.stat().st_size > 0:
            item["sha256"] = sha256(target)
            item["status"] = "already_downloaded"
            results.append(item)
            continue

        try:
            response = session.get(item["url"], timeout=90, stream=True)
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "").lower()
            first = next(response.iter_content(8192), b"")
            if not first.startswith(b"%PDF") and "pdf" not in content_type:
                raise ValueError("Resposta recebida não parece ser um PDF")

            temporary = target.with_suffix(target.suffix + ".part")
            with temporary.open("wb") as output:
                output.write(first)
                for chunk in response.iter_content(1024 * 1024):
                    if chunk:
                        output.write(chunk)

            if temporary.stat().st_size < 100:
                temporary.unlink(missing_ok=True)
                raise ValueError("PDF vazio ou incompleto")

            temporary.replace(target)
            item["sha256"] = sha256(target)
            item["size_bytes"] = target.stat().st_size
            item["status"] = "downloaded"
            LOG.info("Baixado: %s", target.name)
        except Exception as exc:
            item["status"] = "error"
            item["error"] = str(exc)
            LOG.error("Falha em %s: %s", item["url"], exc)

        results.append(item)
        time.sleep(0.3)

    manifest_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    LOG.info("Manifesto salvo: %s (%d documentos)", manifest_path, len(results))
    return results


QUESTION_RE = re.compile(
    r"(?im)^[ \t]*(?:QUEST(?:Ã|A)O)[ \t]*(\d{1,3})"
    r"(?:[ \t]*[\.:ºª\-–—])?[ \t]*"
)


def extract_questions(pdf_path, metadata):
    document = fitz.open(pdf_path)
    pages = []
    for number, page in enumerate(document, start=1):
        text, extraction_method = extract_page_text(page)
        pages.append({
            "page": number,
            "text": text,
            "extraction_method": extraction_method,
            "image_count": len(page.get_images(full=True)),
            "drawing_count": len(page.get_drawings()),
        })

    full_text = "\n".join(
        f"\n[[PAGINA:{page['page']}]]\n{page['text']}" for page in pages
    )
    matches = list(QUESTION_RE.finditer(full_text))
    records = []

    if matches:
        for index, match in enumerate(matches):
            start = match.start()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(full_text)
            content = full_text[start:end].strip()
            page_start = full_text[:start].count("[[PAGINA:")
            page_end = full_text[:end].count("[[PAGINA:")
            number = int(match.group(1))
            covered_pages = pages[page_start:page_end or page_start + 1]
            records.append(make_record(
                content, metadata, number, page_start + 1, max(page_start + 1, page_end),
                extraction_method=("ocr" if any(p["extraction_method"] == "ocr" for p in covered_pages) else "text"),
                image_count=sum(p["image_count"] for p in covered_pages),
                drawing_count=sum(p["drawing_count"] for p in covered_pages),
            ))
    else:
        for page in pages:
            content = page["text"].strip()
            if content:
                records.append(make_record(
                    content, metadata, None, page["page"], page["page"],
                    record_type="page",
                    extraction_method=page["extraction_method"],
                    image_count=page["image_count"],
                    drawing_count=page["drawing_count"],
                ))

    document.close()
    return records, len(pages)


def make_record(
    text, metadata, number, page_start, page_end, record_type="question",
    extraction_method="text", image_count=0, drawing_count=0,
):
    normalized = re.sub(r"[ \t]+", " ", text)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    lower = normalized.lower()

    if any(term in lower for term in ("questão discursiva", "questao discursiva")):
        question_type = "discursiva"
    elif record_type == "page":
        question_type = "não_classificada"
    else:
        question_type = "objetiva"

    return {
        "id": hashlib.sha256(
            f'{metadata.get("sha256", "")}:{number}:{page_start}:{normalized[:200]}'.encode()
        ).hexdigest(),
        "record_type": record_type,
        "question_number": number,
        "question_type": question_type,
        "modality": metadata.get("modality"),
        "year": metadata.get("year"),
        "document_type": metadata.get("document_type"),
        "source_role": classify_source_role(
            metadata.get("filename")
            or str(metadata.get("url") or "").split("?", 1)[0].rsplit("/", 1)[-1]
            or metadata.get("local_path")
            or "",
            description=metadata.get("description", ""),
            url=metadata.get("url", ""),
        ),
        "area": metadata.get("area"),
        "course": metadata.get("course"),
        "knowledge_objects": [],
        "competencies": [],
        "source_file": metadata.get("local_path"),
        "source_url": metadata.get("url"),
        "source_sha256": metadata.get("sha256"),
        "page_start": page_start,
        "page_end": page_end,
        "extraction_method": extraction_method,
        "page_image_count": image_count,
        "page_drawing_count": drawing_count,
        "has_visual_elements": bool(image_count or drawing_count),
        "text": normalized,
        "extracted_at": now(),
    }


def extract():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT_DIR / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit("Manifesto não encontrado. Execute primeiro a coleta.")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    output = OUT_DIR / "questions.jsonl"
    started_monotonic = time.monotonic()
    metrics = {
        "started_at": now(),
        "documents_seen": len(manifest),
        "documents_extracted": 0,
        "documents_failed": 0,
        "pages_extracted": 0,
        "records_extracted": 0,
        "records_by_type": {},
        "errors": [],
    }

    with output.open("w", encoding="utf-8") as stream:
        for item in manifest:
            if item.get("status") not in ("downloaded", "already_downloaded"):
                continue
            path = ROOT / item["local_path"]
            if not path.is_file():
                metrics["documents_failed"] += 1
                metrics["errors"].append({"file": str(path), "error": "Arquivo ausente"})
                continue
            try:
                records, pages = extract_questions(path, item)
                for record in records:
                    stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                    kind = record["record_type"]
                    metrics["records_by_type"][kind] = (
                        metrics["records_by_type"].get(kind, 0) + 1
                    )
                metrics["documents_extracted"] += 1
                metrics["pages_extracted"] += pages
                metrics["records_extracted"] += len(records)
            except Exception as exc:
                metrics["documents_failed"] += 1
                metrics["errors"].append({"file": str(path), "error": str(exc)})
                LOG.exception("Falha extraindo %s", path)

    import random

    questions = []
    if output.exists():
        with output.open(encoding="utf-8") as source:
            questions = [
                json.loads(line) for line in source
                if line.strip() and json.loads(line).get("record_type") == "question"
            ]
    random.Random(42).shuffle(questions)
    sample = questions[:50]
    metrics["finished_at"] = now()
    metrics["duration_seconds"] = round(time.monotonic() - started_monotonic, 3)
    metrics["records_per_second"] = round(
        metrics["records_extracted"] / metrics["duration_seconds"], 3
    ) if metrics["duration_seconds"] > 0 else None
    metrics["questions_available_for_validation"] = len(questions)
    metrics["validation_sample_questions"] = len(sample)
    metrics["validation_sample_meets_minimum"] = len(sample) >= 50

    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    (METRICS_DIR / "amostra-50-questoes.json").write_text(
        json.dumps(sample, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (METRICS_DIR / "fase3-extracao.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    LOG.info("Extração concluída: %s", json.dumps(metrics, ensure_ascii=False))
    if len(sample) < 50:
        LOG.warning("Amostra de validação possui %s questões; são necessárias 50.", len(sample))
    return metrics


def main():
    parser = argparse.ArgumentParser(description="Coleta e extração de documentos ENADE")
    parser.add_argument("command", choices=("collect", "extract", "all"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    if args.command in ("collect", "all"):
        collect()
    if args.command in ("extract", "all"):
        extract()


if __name__ == "__main__":
    main()
