import hashlib
import json
import os
import re
import secrets
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import quote
from xml.sax.saxutils import escape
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
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pathlib import Path
from requests_gssapi import HTTPSPNEGOAuth, OPTIONAL

ES_URL = os.getenv("ELASTICSEARCH_URL", "https://elasticsearch:9200").rstrip("/")
ES_CA = os.getenv("ELASTICSEARCH_CA", "/etc/ssl/certs/enade-http-ca.crt")
INDEX = os.getenv("ELASTICSEARCH_INDEX", "enade-questions-v2")

LDAP_URL = os.getenv("LDAP_URL", "ldap://ldap:389")
LDAP_BASE_DN = os.getenv("LDAP_BASE_DN", "dc=enade,dc=local")
LDAP_USERS_DN = f"ou=usuarios,{LDAP_BASE_DN}"
LDAP_GROUPS_DN = f"ou=grupos,{LDAP_BASE_DN}"

REDIS_URL = os.getenv(
    "REDIS_URL",
    "redis://:redis_dev_password@redis:6379/0",
)
SESSION_TTL = int(os.getenv("SESSION_TTL_SECONDS", "1800"))
QUERY_CACHE_TTL = int(os.getenv("QUERY_CACHE_TTL_SECONDS", "60"))
CART_MAX_ITEMS = int(os.getenv("CART_MAX_ITEMS", "100"))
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


class CartItemRequest(BaseModel):
    document_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")


def _cache_version() -> str:
    try:
        return redis_client.get("cache:questions:version") or "0"
    except redis.RedisError:
        return "0"


def _cart_key(session_id: str) -> str:
    return f"cart:{session_id}"


def _load_cart_ids(session_id: str) -> list[str]:
    try:
        return redis_client.lrange(_cart_key(session_id), 0, CART_MAX_ITEMS - 1)
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="Carrinho indisponível no Redis.") from exc


def _get_document(document_id: str) -> dict:
    try:
        response = es_session.get(f"{ES_URL}/{INDEX}/_doc/{quote(document_id, safe='')}", timeout=15)
        if response.status_code == 404:
            raise HTTPException(status_code=404, detail="Registro não encontrado.")
        response.raise_for_status()
        result = response.json()
        return {**result.get("_source", {}), "id": result.get("_id", document_id)}
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail="Falha ao consultar o Elasticsearch.") from exc


def _fetch_cart_items(ids: list[str], role: str) -> list[dict]:
    if not ids:
        return []
    try:
        response = es_session.post(f"{ES_URL}/{INDEX}/_mget", json={"ids": ids}, timeout=20)
        response.raise_for_status()
        docs = response.json().get("docs", [])
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail="Falha ao recuperar o carrinho.") from exc
    items = []
    for doc in docs:
        if not doc.get("found"):
            continue
        source = doc.get("_source", {})
        if role == "aluno" and source.get("source_role") != "exam":
            continue
        items.append({**source, "id": doc.get("_id")})
    return items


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
            redis_client.delete(f"session:{session_id}", _cart_key(session_id))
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
    q: Optional[str] = None,
    year: Optional[int] = None,
    document_type: Optional[str] = None,
    modality: Optional[str] = None,
    question_type: Optional[str] = None,
    record_type: Optional[str] = None,
    area: Optional[str] = None,
    course: Optional[str] = None,
    competency: Optional[str] = None,
    knowledge_object: Optional[str] = None,
    page: int = 1,
    per_page: int = 20,
    user: dict = Depends(get_current_user),
):
    role = user.get("role")
    if role not in {"aluno", "professor"}:
        raise HTTPException(status_code=403, detail="Perfil não autorizado.")
    if year is not None and not 2000 <= year <= 2100:
        raise HTTPException(status_code=422, detail="Ano fora do intervalo permitido.")
    if page < 1 or not 1 <= per_page <= 100:
        raise HTTPException(status_code=422, detail="Paginação inválida.")

    filters = []
    exact_filters = {
        "document_type": document_type,
        "modality": modality,
        "question_type": question_type,
        "record_type": record_type,
        "area": area,
        "course": course,
    }
    for field, value in exact_filters.items():
        if value:
            filters.append({"term": {field: value}})
    if competency:
        filters.append({"term": {"competencies": competency}})
    if knowledge_object:
        filters.append({"term": {"knowledge_objects": knowledge_object}})
    if year is not None:
        filters.append({"term": {"year": year}})

    bool_query = {"filter": filters}
    if q:
        bool_query["must"] = [{
            "multi_match": {
                "query": q,
                "fields": ["text^3", "course", "area", "competencies", "knowledge_objects"],
                "type": "best_fields",
                "operator": "and",
            }
        }]
    if role == "aluno":
        filters.append({"term": {"source_role": "exam"}})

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
        "highlight": {
            "pre_tags": ["<mark>"],
            "post_tags": ["</mark>"],
            "fields": {"text": {"fragment_size": 220, "number_of_fragments": 3}},
        } if q else {"fields": {"text": {"number_of_fragments": 0}}},
    }

    cache_material = json.dumps(
        {"role": role, "payload": payload, "version": _cache_version()},
        sort_keys=True, ensure_ascii=False,
    ).encode("utf-8")
    cache_key = "cache:questions:" + hashlib.sha256(cache_material).hexdigest()
    try:
        cached = redis_client.get(cache_key)
        if cached:
            cached_result = json.loads(cached)
            cached_result.setdefault("cache", {})["hit"] = True
            try:
                redis_client.incr("cache:questions:hits")
            except redis.RedisError:
                pass
            return cached_result
        try:
            redis_client.incr("cache:questions:misses")
        except redis.RedisError:
            pass
    except (redis.RedisError, json.JSONDecodeError, TypeError):
        pass

    try:
        response = es_session.post(f"{ES_URL}/{INDEX}/_search", json=payload, timeout=30)
        response.raise_for_status()
        result = response.json()
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail="Falha ao consultar o Elasticsearch.") from exc

    total_data = result["hits"]["total"]
    total = total_data["value"] if isinstance(total_data, dict) else total_data
    items = []
    for hit in result["hits"]["hits"]:
        item = {**hit["_source"], "id": hit["_id"]}
        if hit.get("highlight"):
            item["highlights"] = hit["highlight"]
        items.append(item)
    output = {
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": (total + per_page - 1) // per_page,
        "items": items,
        "cache": {"enabled": True, "ttl_seconds": QUERY_CACHE_TTL, "hit": False},
    }
    try:
        redis_client.setex(cache_key, QUERY_CACHE_TTL, json.dumps(output, ensure_ascii=False))
    except redis.RedisError:
        pass
    return output


@app.get("/api/v1/cart")
def get_cart(
    session_id: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE),
    user: dict = Depends(get_current_user),
):
    if not session_id:
        raise HTTPException(status_code=401, detail="Sessão necessária.")
    if user.get("role") not in {"aluno", "professor"}:
        raise HTTPException(status_code=403, detail="Perfil não autorizado.")
    items = _fetch_cart_items(_load_cart_ids(session_id), user.get("role"))
    return {"items": items, "total": len(items), "limit": CART_MAX_ITEMS}


@app.post("/api/v1/cart/items", status_code=201)
def add_cart_item(
    data: CartItemRequest,
    session_id: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE),
    user: dict = Depends(get_current_user),
):
    if not session_id:
        raise HTTPException(status_code=401, detail="Sessão necessária.")
    if user.get("role") not in {"aluno", "professor"}:
        raise HTTPException(status_code=403, detail="Perfil não autorizado.")
    item = _get_document(data.document_id)
    if user.get("role") == "aluno" and item.get("source_role") != "exam":
        raise HTTPException(status_code=403, detail="Aluno não pode adicionar gabaritos ao carrinho.")
    key = _cart_key(session_id)
    try:
        current = redis_client.lrange(key, 0, CART_MAX_ITEMS - 1)
        if data.document_id not in current:
            if len(current) >= CART_MAX_ITEMS:
                raise HTTPException(status_code=409, detail=f"Limite de {CART_MAX_ITEMS} itens no carrinho.")
            redis_client.rpush(key, data.document_id)
            redis_client.expire(key, SESSION_TTL)
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="Não foi possível atualizar o carrinho.") from exc
    return {"added": True, "document_id": data.document_id}


@app.delete("/api/v1/cart/items/{document_id}")
def remove_cart_item(
    document_id: str,
    session_id: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE),
    user: dict = Depends(get_current_user),
):
    if not session_id:
        raise HTTPException(status_code=401, detail="Sessão necessária.")
    try:
        redis_client.lrem(_cart_key(session_id), 0, document_id)
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="Não foi possível atualizar o carrinho.") from exc
    return {"removed": True, "document_id": document_id}


@app.delete("/api/v1/cart")
def clear_cart(
    session_id: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE),
    user: dict = Depends(get_current_user),
):
    if not session_id:
        raise HTTPException(status_code=401, detail="Sessão necessária.")
    try:
        redis_client.delete(_cart_key(session_id))
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="Não foi possível limpar o carrinho.") from exc
    return {"cleared": True}


@app.get("/api/v1/cart/export")
def export_cart(
    format: str = Query(default="json", pattern="^(json|pdf)$"),
    session_id: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE),
    user: dict = Depends(require_professor),
):
    if not session_id:
        raise HTTPException(status_code=401, detail="Sessão necessária.")
    items = _fetch_cart_items(_load_cart_ids(session_id), "professor")
    if format == "json":
        return JSONResponse(
            content={"generated_at": datetime.now(timezone.utc).isoformat(), "total": len(items), "items": items},
            headers={"Content-Disposition": 'attachment; filename="simulado-enade.json"'},
        )

    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, title="Simulado ENADE")
    styles = getSampleStyleSheet()
    font_path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if font_path.exists():
        try:
            pdfmetrics.registerFont(TTFont("DejaVu", str(font_path)))
            for style_name in ("Title", "Heading2", "BodyText"):
                styles[style_name].fontName = "DejaVu"
        except Exception:
            pass
    story = [Paragraph("Simulado ENADE", styles["Title"]), Spacer(1, 12)]
    for number, item in enumerate(items, start=1):
        title = f"Questão {item.get('question_number') or number} — {item.get('year') or 'Ano não informado'}"
        story.append(Paragraph(escape(title), styles["Heading2"]))
        story.append(Paragraph(escape(str(item.get("text") or "Texto não disponível.")), styles["BodyText"]))
        story.append(Spacer(1, 10))
    document.build(story)
    buffer.seek(0)
    return StreamingResponse(
        buffer, media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="simulado-enade.pdf"'},
    )


@app.get("/api/v1/analytics/cache")
def get_cache_metrics(user: dict = Depends(require_professor)):
    try:
        hits = int(redis_client.get("cache:questions:hits") or 0)
        misses = int(redis_client.get("cache:questions:misses") or 0)
        total = hits + misses
        return {
            "hits": hits,
            "misses": misses,
            "requests": total,
            "hit_rate": (hits / total) if total else 0.0,
            "ttl_seconds": QUERY_CACHE_TTL,
            "policy": "versioned invalidation on successful indexing; TTL expiration",
        }
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="Métricas Redis indisponíveis.") from exc


@app.get("/api/v1/analytics")
def get_analytics(
    year: Optional[int] = None,
    modality: Optional[str] = None,
    document_type: Optional[str] = None,
    area: Optional[str] = None,
    course: Optional[str] = None,
    user: dict = Depends(require_professor),
):
    filters = []
    if year is not None and not 2000 <= year <= 2100:
        raise HTTPException(status_code=422, detail="Ano fora do intervalo permitido.")

    if year is not None:
        filters.append({"term": {"year": year}})
    if modality:
        filters.append({"term": {"modality": modality}})
    if document_type:
        filters.append({"term": {"document_type": document_type}})
    if area:
        filters.append({"term": {"area": area}})
    if course:
        filters.append({"term": {"course": course}})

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
            "by_modality": {"terms": {"field": "modality", "size": 50}},
            "by_document_type": {
                "terms": {"field": "document_type", "size": 50}
            },
            "by_question_type": {
                "terms": {"field": "question_type", "size": 50}
            },
            "by_record_type": {
                "terms": {"field": "record_type", "size": 50}
            },
            "by_area": {"terms": {"field": "area", "size": 100}},
            "by_course": {"terms": {"field": "course", "size": 200}},
            "competencies_over_time": {
                "histogram": {"field": "year", "interval": 1, "min_doc_count": 0},
                "aggs": {"competencies": {"terms": {"field": "competencies", "size": 100}}},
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
        "by_area": buckets("by_area") if "by_area" in result.get("aggregations", {}) else [],
        "by_course": buckets("by_course") if "by_course" in result.get("aggregations", {}) else [],
        "competencies_over_time": result.get("aggregations", {}).get("competencies_over_time", {}).get("buckets", []),
    }
