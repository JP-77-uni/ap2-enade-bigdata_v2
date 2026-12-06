import os
from typing import Optional

import requests
from fastapi import FastAPI, HTTPException, Query
from requests_gssapi import HTTPSPNEGOAuth, OPTIONAL

ES_URL = os.getenv("ELASTICSEARCH_URL", "https://elasticsearch:9200").rstrip("/")
ES_CA = os.getenv("ELASTICSEARCH_CA", "/etc/ssl/certs/enade-http-ca.crt")
INDEX = os.getenv("ELASTICSEARCH_INDEX", "enade-questions")

session = requests.Session()
session.auth = HTTPSPNEGOAuth(mutual_authentication=OPTIONAL)
session.verify = ES_CA

app = FastAPI(
    title="ENADE Big Data API",
    description="API de consulta aos registros extraídos das provas do ENADE.",
    version="1.0.0",
)


@app.get("/health")
def health():
    try:
        response = session.get(
            f"{ES_URL}/_security/_authenticate",
            timeout=10,
        )
        response.raise_for_status()
        identity = response.json()
        return {
            "status": "healthy",
            "elasticsearch": "connected",
            "authenticated_as": identity.get("username"),
        }
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=503,
            detail="Elasticsearch indisponível ou autenticação Kerberos falhou.",
        ) from exc


@app.get("/api/v1/questions")
def list_questions(
    q: Optional[str] = Query(default=None, description="Busca textual"),
    year: Optional[int] = Query(default=None, ge=2000, le=2100),
    document_type: Optional[str] = None,
    modality: Optional[str] = None,
    question_type: Optional[str] = None,
    record_type: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
):
    filters = []

    exact_filters = {
        "document_type": document_type,
        "modality": modality,
        "question_type": question_type,
        "record_type": record_type,
    }

    for field, value in exact_filters.items():
        if value:
            filters.append({"term": {f"{field}.keyword": value}})

    if year is not None:
        filters.append({"term": {"year": year}})

    query = {"bool": {"filter": filters}}

    if q:
        query["bool"]["must"] = [
            {
                "multi_match": {
                    "query": q,
                    "fields": ["text"],
                    "type": "best_fields",
                }
            }
        ]

    offset = (page - 1) * per_page

    payload = {
        "query": query,
        "from": offset,
        "size": per_page,
        "track_total_hits": True,
        "sort": [
            {"year": {"order": "desc", "missing": "_last"}},
            {"page_start": {"order": "asc", "missing": "_last"}},
        ],
    }

    try:
        response = session.post(
            f"{ES_URL}/{INDEX}/_search",
            json=payload,
            timeout=30,
        )
        response.raise_for_status()
        result = response.json()
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail="Falha ao consultar o Elasticsearch.",
        ) from exc

    total_data = result["hits"]["total"]
    total = total_data["value"] if isinstance(total_data, dict) else total_data

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": (total + per_page - 1) // per_page,
        "items": [
            {
                **hit["_source"],
                "id": hit["_id"],
            }
            for hit in result["hits"]["hits"]
        ],
    }
