#!/usr/bin/env bash
set -euo pipefail

: "${ELASTICSEARCH_PASSWORD:?ELASTICSEARCH_PASSWORD não definida}"
ES_URL="https://localhost:${ELASTICSEARCH_PORT:-29200}"
CA="secrets/elasticsearch/runtime-certs/http-ca.crt"
OLD_INDEX="enade-questions"
NEW_INDEX="enade-questions-v2"

[[ -f "$CA" ]] || { echo "CA não encontrada: $CA" >&2; exit 1; }
curl_es() { curl --silent --show-error --fail --cacert "$CA" -u "elastic:${ELASTICSEARCH_PASSWORD}" "$@"; }

if ! curl_es -I "$ES_URL/$NEW_INDEX" >/dev/null 2>&1; then
  echo "Criando índice $NEW_INDEX com analisador PT-BR..."
  curl_es -X PUT "$ES_URL/$NEW_INDEX" -H 'Content-Type: application/json' -d @- <<'JSON'
{
  "settings": {
    "number_of_shards": 1,
    "number_of_replicas": 0,
    "refresh_interval": "5s",
    "analysis": {
      "filter": {
        "pt_br_stop": {"type": "stop", "stopwords": "_brazilian_"},
        "pt_br_stemmer": {"type": "stemmer", "language": "brazilian"},
        "enade_synonyms": {
          "type": "synonym_graph",
          "lenient": true,
          "synonyms": [
            "ti, tecnologia da informacao => tecnologia da informacao",
            "ia, inteligencia artificial => inteligencia artificial",
            "si, sistemas de informacao => sistemas de informacao",
            "computacao, ciencia da computacao => computacao",
            "seguranca da informacao, ciberseguranca => seguranca da informacao"
          ]
        }
      },
      "analyzer": {
        "enade_pt_br": {
          "tokenizer": "standard",
          "filter": ["lowercase", "asciifolding", "pt_br_stop", "enade_synonyms", "pt_br_stemmer"]
        }
      }
    }
  },
  "mappings": {
    "dynamic": "true",
    "properties": {
      "text": {"type": "text", "analyzer": "enade_pt_br", "search_analyzer": "enade_pt_br"},
      "year": {"type": "integer"},
      "area": {"type": "text", "analyzer": "enade_pt_br", "fields": {"keyword": {"type": "keyword", "ignore_above": 256}}},
      "course": {"type": "text", "analyzer": "enade_pt_br", "fields": {"keyword": {"type": "keyword", "ignore_above": 256}}},
      "competencies": {"type": "text", "analyzer": "enade_pt_br", "fields": {"keyword": {"type": "keyword", "ignore_above": 512}}},
      "knowledge_objects": {"type": "text", "analyzer": "enade_pt_br", "fields": {"keyword": {"type": "keyword", "ignore_above": 512}}},
      "modality": {"type": "text", "fields": {"keyword": {"type": "keyword", "ignore_above": 256}}},
      "document_type": {"type": "text", "fields": {"keyword": {"type": "keyword", "ignore_above": 256}}},
      "question_type": {"type": "text", "fields": {"keyword": {"type": "keyword", "ignore_above": 256}}},
      "record_type": {"type": "text", "fields": {"keyword": {"type": "keyword", "ignore_above": 256}}},
      "source_role": {"type": "text", "fields": {"keyword": {"type": "keyword", "ignore_above": 256}}},
      "source_sha256": {"type": "keyword"},
      "source_file": {"type": "keyword", "ignore_above": 1024},
      "source_url": {"type": "keyword", "ignore_above": 2048},
      "page_start": {"type": "integer"},
      "page_end": {"type": "integer"},
      "extracted_at": {"type": "date"}
    }
  }
}
JSON
else
  echo "Índice $NEW_INDEX já existe; nenhuma recriação será feita."
fi

if curl_es -I "$ES_URL/$OLD_INDEX" >/dev/null 2>&1; then
  OLD_COUNT=$(curl_es "$ES_URL/$OLD_INDEX/_count" | python3 -c 'import json,sys; print(json.load(sys.stdin)["count"])')
  NEW_COUNT=$(curl_es "$ES_URL/$NEW_INDEX/_count" | python3 -c 'import json,sys; print(json.load(sys.stdin)["count"])')
  if [[ "$OLD_COUNT" -gt 0 && "$NEW_COUNT" -eq 0 ]]; then
    echo "Migrando $OLD_COUNT documentos de $OLD_INDEX para $NEW_INDEX..."
    curl_es -X POST "$ES_URL/_reindex?wait_for_completion=true&refresh=true" \
      -H 'Content-Type: application/json' \
      -d "{\"source\":{\"index\":\"$OLD_INDEX\"},\"dest\":{\"index\":\"$NEW_INDEX\"}}"
  fi
fi

echo "Contagem final:"
curl_es "$ES_URL/$NEW_INDEX/_count"
echo
echo "Índice pronto. API e consumidor configurados para $NEW_INDEX."
