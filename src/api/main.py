import json
import os
import re
import secrets
from typing import Optional

import redis
import requests
from ldap3 import Connection, Server, SUBTREE
from ldap3.core.exceptions import LDAPException
from fastapi import (
    Cookie,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Response,
)
from pydantic import BaseModel, Field
from requests_gssapi import HTTPSPNEGOAuth, OPTIONAL

ES_URL = os.getenv("ELASTICSEARCH_URL", "https://elasticsearch:9200").rstrip("/")
ES_CA = os.getenv("ELASTICSEARCH_CA", "/etc/ssl/certs/enade-http-ca.crt")
INDEX = os.getenv("ELASTICSEARCH_INDEX", "enade-questions")

LDAP_URL = os.getenv("LDAP_URL", "ldap://ldap:389")
LDAP_BASE_DN = os.getenv("LDAP_BASE_DN", "dc=enade,dc=local")
LDAP_USERS_DN = f"ou=usuarios,{LDAP_BASE_DN}"
LDAP_GROUPS_DN = f"ou=grupos,{LDAP_BASE_DN}"

REDIS_URL = os.getenv(
    "REDIS_URL",
    "redis://:redis_dev_password@redis:6379/0",
)
SESSION_TTL = int(os.getenv("SESSION_TTL_SECONDS", "1800"))
SESSION_COOKIE = "enade_session"
COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"

session_secret = os.getenv("SESSION_SECRET")
if not session_secret or len(session_secret) < 32:
    raise RuntimeError(
        "SESSION_SECRET deve existir e possuir pelo menos 32 caracteres."
    )

redis_client = redis.Redis.from_url(
    REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=5,
    socket_timeout=5,
)

es_session = requests.Session()
es_session.auth = HTTPSPNEGOAuth(mutual_authentication=OPTIONAL)
es_session.verify = ES_CA

app = FastAPI(
    title="ENADE Big Data API",
    description="API de consulta aos registros extraídos das provas do ENADE.",
    version="1.1.0",
)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


def ldap_authenticate(username: str, password: str) -> dict:
    if not re.fullmatch(r"[a-zA-Z0-9._-]+", username):
        raise HTTPException(status_code=401, detail="Credenciais inválidas.")

    user_dn = f"uid={username},{LDAP_USERS_DN}"
    server = Server(LDAP_URL, connect_timeout=5)

    # Primeiro: valida a senha usando o próprio usuário.
    try:
        user_connection = Connection(
            server,
            user=user_dn,
            password=password,
            auto_bind=True,
            receive_timeout=5,
        )
        user_connection.unbind()
    except LDAPException as exc:
        raise HTTPException(
            status_code=401,
            detail="Credenciais LDAP inválidas.",
        ) from exc

    # Segundo: consulta os grupos usando uma conta técnica de leitura.
    admin_dn = os.getenv("LDAP_ADMIN_DN", f"cn=admin,{LDAP_BASE_DN}")
    admin_password = os.getenv("LDAP_ADMIN_PASSWORD")

    if not admin_password:
        raise HTTPException(
            status_code=503,
            detail="Credencial técnica de consulta LDAP não configurada.",
        )

    try:
        admin_connection = Connection(
            server,
            user=admin_dn,
            password=admin_password,
            auto_bind=True,
            receive_timeout=5,
        )

        try:
            admin_connection.search(
                search_base=LDAP_GROUPS_DN,
                search_filter=f"(member={user_dn})",
                search_scope=SUBTREE,
                attributes=["cn"],
            )

            groups = {
                entry.cn.value
                for entry in admin_connection.entries
                if hasattr(entry, "cn") and entry.cn.value
            }
        finally:
            admin_connection.unbind()

    except LDAPException as exc:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar os grupos LDAP.",
        ) from exc

    if "professor" in groups:
        role = "professor"
    elif "aluno" in groups:
        role = "aluno"
    else:
        raise HTTPException(
            status_code=403,
            detail="Usuário não pertence a um perfil autorizado.",
        )

    return {"username": username, "role": role}

def get_current_user(
    session_id: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE),
) -> dict:
    if not session_id:
        raise HTTPException(
            status_code=401,
            detail="Autenticação necessária.",
        )

    try:
        stored = redis_client.get(f"session:{session_id}")
    except redis.RedisError as exc:
        raise HTTPException(
            status_code=503,
            detail="Serviço de sessões indisponível.",
        ) from exc

    if not stored:
        raise HTTPException(
            status_code=401,
            detail="Sessão inválida ou expirada.",
        )

    try:
        return json.loads(stored)
    except (TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=401,
            detail="Sessão inválida.",
        ) from exc


def require_professor(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "professor":
        raise HTTPException(
            status_code=403,
            detail="Acesso permitido somente a professores.",
        )
    return user


@app.post("/api/v1/auth/login")
def login(data: LoginRequest, response: Response):
    user = ldap_authenticate(data.username, data.password)
    session_id = secrets.token_urlsafe(32)

    try:
        redis_client.setex(
            f"session:{session_id}",
            SESSION_TTL,
            json.dumps(user),
        )
    except redis.RedisError as exc:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível criar a sessão.",
        ) from exc

    response.set_cookie(
        key=SESSION_COOKIE,
        value=session_id,
        max_age=SESSION_TTL,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )

    return {
        "authenticated": True,
        "username": user["username"],
        "role": user["role"],
        "expires_in": SESSION_TTL,
    }


@app.get("/api/v1/auth/me")
def auth_me(user: dict = Depends(get_current_user)):
    return {
        "authenticated": True,
        "username": user["username"],
        "role": user["role"],
    }


@app.post("/api/v1/auth/logout")
def logout(
    response: Response,
    session_id: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE),
):
    if session_id:
        try:
            redis_client.delete(f"session:{session_id}")
        except redis.RedisError as exc:
            raise HTTPException(
                status_code=503,
                detail="Não foi possível encerrar a sessão no Redis.",
            ) from exc

    response.delete_cookie(
        key=SESSION_COOKIE,
        path="/",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
    )
    return {"authenticated": False}


@app.get("/health")
def health():
    try:
        response = es_session.get(
            f"{ES_URL}/_security/_authenticate",
            timeout=10,
        )
        response.raise_for_status()
        identity = response.json()
        redis_client.ping()

        return {
            "status": "healthy",
            "elasticsearch": "connected",
            "authenticated_as": identity.get("username"),
            "redis": "connected",
        }
    except (requests.RequestException, redis.RedisError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Elasticsearch, Kerberos ou Redis indisponível.",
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
    user: dict = Depends(get_current_user),
):
    role = user.get("role")

    if role not in {"aluno", "professor"}:
        raise HTTPException(status_code=403, detail="Perfil não autorizado.")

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

    bool_query = {"filter": filters}

    if q:
        bool_query["must"] = [
            {
                "multi_match": {
                    "query": q,
                    "fields": ["text"],
                    "type": "best_fields",
                }
            }
        ]

    # Segurança: alunos só podem consultar documentos cuja
    # origem foi classificada explicitamente como prova.
    # document_type não é confiável para autorização.
    if role == "aluno":
        filters.append({"term": {"source_role.keyword": "exam"}})

    offset = (page - 1) * per_page

    payload = {
        "query": {"bool": bool_query},
        "from": offset,
        "size": per_page,
        "track_total_hits": True,
        "sort": [
            {"year": {"order": "desc", "missing": "_last"}},
            {"page_start": {"order": "asc", "missing": "_last"}},
        ],
    }

    try:
        response = es_session.post(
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
            {**hit["_source"], "id": hit["_id"]}
            for hit in result["hits"]["hits"]
        ],
    }


@app.get("/api/v1/analytics")
def get_analytics(
    year: Optional[int] = Query(default=None, ge=2000, le=2100),
    modality: Optional[str] = None,
    document_type: Optional[str] = None,
    user: dict = Depends(require_professor),
):
    filters = []

    if year is not None:
        filters.append({"term": {"year": year}})
    if modality:
        filters.append({"term": {"modality.keyword": modality}})
    if document_type:
        filters.append({"term": {"document_type.keyword": document_type}})

    payload = {
        "size": 0,
        "track_total_hits": True,
        "query": {"bool": {"filter": filters}},
        "aggs": {
            "by_year": {
                "terms": {
                    "field": "year",
                    "size": 100,
                    "order": {"_key": "asc"},
                }
            },
            "by_modality": {"terms": {"field": "modality.keyword", "size": 50}},
            "by_document_type": {
                "terms": {"field": "document_type.keyword", "size": 50}
            },
            "by_question_type": {
                "terms": {"field": "question_type.keyword", "size": 50}
            },
            "by_record_type": {
                "terms": {"field": "record_type.keyword", "size": 50}
            },
        },
    }

    try:
        response = es_session.post(
            f"{ES_URL}/{INDEX}/_search",
            json=payload,
            timeout=30,
        )
        response.raise_for_status()
        result = response.json()
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail="Falha ao consultar as agregações do Elasticsearch.",
        ) from exc

    def buckets(name):
        return [
            {"label": item["key"], "count": item["doc_count"]}
            for item in result["aggregations"][name]["buckets"]
        ]

    total_data = result["hits"]["total"]
    total = total_data["value"] if isinstance(total_data, dict) else total_data

    record_types = {
        item["label"]: item["count"]
        for item in buckets("by_record_type")
    }

    return {
        "total_records": total,
        "total_questions": record_types.get("question", 0),
        "total_pages": record_types.get("page", 0),
        "by_year": buckets("by_year"),
        "by_modality": buckets("by_modality"),
        "by_document_type": buckets("by_document_type"),
        "by_question_type": buckets("by_question_type"),
        "by_record_type": buckets("by_record_type"),
    }
