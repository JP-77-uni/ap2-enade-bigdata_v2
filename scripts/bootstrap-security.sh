#!/bin/bash
set -euo pipefail

if [ ! -f .env ]; then
    echo "ERRO: arquivo .env não encontrado."
    exit 1
fi

set -a
source .env
set +a

: "${LDAP_ADMIN_PASSWORD:?LDAP_ADMIN_PASSWORD não definida}"
: "${LDAP_ALUNO_PASSWORD:?LDAP_ALUNO_PASSWORD não definida}"
: "${LDAP_PROFESSOR_PASSWORD:?LDAP_PROFESSOR_PASSWORD não definida}"
: "${KERBEROS_REALM:?KERBEROS_REALM não definida}"
: "${ELASTICSEARCH_PASSWORD:?ELASTICSEARCH_PASSWORD não definida}"

echo "Iniciando LDAP e Kerberos..."
docker compose up -d ldap kerberos

echo "Aguardando LDAP..."
deadline=$((SECONDS + 180))

until docker compose exec -T ldap \
    ldapsearch -x -H ldap://localhost:389 \
    -b "" -s base namingContexts >/dev/null 2>&1; do
    if (( SECONDS >= deadline )); then
        echo "ERRO: LDAP indisponível."
        docker compose logs --tail=80 ldap
        exit 1
    fi
    sleep 3
done

echo "Executando bootstrap LDAP..."
docker compose exec -T \
    -e LDAP_ADMIN_PASSWORD="${LDAP_ADMIN_PASSWORD}" \
    -e LDAP_ALUNO_PASSWORD="${LDAP_ALUNO_PASSWORD}" \
    -e LDAP_PROFESSOR_PASSWORD="${LDAP_PROFESSOR_PASSWORD}" \
    ldap bash -s < infrastructure/ldap/bootstrap.sh

echo "Provisionando usuários Kerberos..."
docker compose exec -T \
    -e KERBEROS_REALM="${KERBEROS_REALM}" \
    -e ALUNO_PASSWORD="${LDAP_ALUNO_PASSWORD}" \
    -e PROFESSOR_PASSWORD="${LDAP_PROFESSOR_PASSWORD}" \
    kerberos bash -s < infrastructure/kerberos/bootstrap-users.sh

echo "Iniciando Kafka..."
docker compose up -d kafka

echo "Aguardando Kafka..."
deadline=$((SECONDS + 180))

until [ "$(docker compose ps --status running -q kafka | wc -l)" -gt 0 ] &&
    docker compose exec -T kafka \
    /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server kafka:9092 \
    --command-config /etc/kafka/kafka-client.properties \
    --list >/dev/null 2>&1; do
    if (( SECONDS >= deadline )); then
        echo "ERRO: Kafka não ficou disponível."
        docker compose logs --tail=80 kafka
        exit 1
    fi
    sleep 5
done

echo "Configurando segurança do Elasticsearch..."
bash scripts/bootstrap-elasticsearch-security.sh

echo "Bootstrap de segurança concluído."
