#!/bin/bash
set -euo pipefail

: "${ELASTICSEARCH_PASSWORD:?ELASTICSEARCH_PASSWORD não definida}"

ES_URL="https://localhost:${ELASTICSEARCH_PORT:-29200}"
CA="secrets/elasticsearch/runtime-certs/http-ca.crt"

if [ ! -f "$CA" ]; then
    echo "ERRO: certificado CA não encontrado: $CA"
    exit 1
fi

echo "Aguardando Elasticsearch..."
deadline=$((SECONDS + 180))

until curl -fsS --cacert "$CA" \
    -u "elastic:${ELASTICSEARCH_PASSWORD}" \
    "$ES_URL/_cluster/health" >/dev/null 2>&1; do
    if (( SECONDS >= deadline )); then
        echo "ERRO: Elasticsearch indisponível."
        exit 1
    fi
    sleep 5
done

echo "Configurando role enade_aluno..."
curl -fsS --cacert "$CA" \
    -u "elastic:${ELASTICSEARCH_PASSWORD}" \
    -X PUT "$ES_URL/_security/role/enade_aluno" \
    -H 'Content-Type: application/json' \
    -d '{"cluster":[],"indices":[{"names":["enade-*"],"privileges":["read","view_index_metadata"],"query":"{\"term\":{\"source_role\":\"exam\"}}","allow_restricted_indices":false}]}'

echo
echo "Configurando role enade_professor..."
curl -fsS --cacert "$CA" \
    -u "elastic:${ELASTICSEARCH_PASSWORD}" \
    -X PUT "$ES_URL/_security/role/enade_professor" \
    -H 'Content-Type: application/json' \
    -d '{"cluster":[],"indices":[{"names":["enade-*"],"privileges":["read","view_index_metadata","write"],"allow_restricted_indices":false}]}'

echo
echo "Configurando mapping do aluno..."
curl -fsS --cacert "$CA" \
    -u "elastic:${ELASTICSEARCH_PASSWORD}" \
    -X PUT "$ES_URL/_security/role_mapping/mapping_enade_aluno" \
    -H 'Content-Type: application/json' \
    -d '{"enabled":true,"roles":["enade_aluno"],"rules":{"all":[{"field":{"username":"aluno"}},{"field":{"realm.name":"kerb1"}}]}}'

echo
echo "Configurando mapping do professor..."
curl -fsS --cacert "$CA" \
    -u "elastic:${ELASTICSEARCH_PASSWORD}" \
    -X PUT "$ES_URL/_security/role_mapping/mapping_enade_professor" \
    -H 'Content-Type: application/json' \
    -d '{"enabled":true,"roles":["enade_professor"],"rules":{"all":[{"field":{"username":"professor"}},{"field":{"realm.name":"kerb1"}}]}}'

echo
echo "Roles e mappings Elasticsearch configurados."

echo
echo "Configurando role exclusiva do indexador..."
curl -fsS --cacert "$CA" \
    -u "elastic:${ELASTICSEARCH_PASSWORD}" \
    -X PUT "$ES_URL/_security/role/enade_ingestor" \
    -H 'Content-Type: application/json' \
    -d '{"cluster":[],"indices":[{"names":["enade-*"],"privileges":["write","create_index","view_index_metadata"],"allow_restricted_indices":false}]}'

echo
echo "Configurando mapping do principal api..."
curl -fsS --cacert "$CA" \
    -u "elastic:${ELASTICSEARCH_PASSWORD}" \
    -X PUT "$ES_URL/_security/role_mapping/mapping_enade_ingestor" \
    -H 'Content-Type: application/json' \
    -d '{"enabled":true,"roles":["enade_ingestor"],"rules":{"all":[{"field":{"username":"api/api"}},{"field":{"realm.name":"kerb1"}}]}}'

echo
echo "Role e mapping do indexador configurados."

echo
echo "Configurando role exclusiva de leitura da API..."
curl -fsS --cacert "$CA" \
    -u "elastic:${ELASTICSEARCH_PASSWORD}" \
    -X PUT "$ES_URL/_security/role/enade_api_reader" \
    -H 'Content-Type: application/json' \
    -d '{"cluster":[],"indices":[{"names":["enade-*"],"privileges":["read","view_index_metadata"],"allow_restricted_indices":false}]}'

echo
echo "Configurando mapping da API de leitura..."
curl -fsS --cacert "$CA" \
    -u "elastic:${ELASTICSEARCH_PASSWORD}" \
    -X PUT "$ES_URL/_security/role_mapping/mapping_enade_api_reader" \
    -H 'Content-Type: application/json' \
    -d '{"enabled":true,"roles":["enade_api_reader"],"rules":{"all":[{"field":{"username":"api-reader/api-reader"}},{"field":{"realm.name":"kerb1"}}]}}'

echo
echo "Role e mapping da API de leitura configurados."
