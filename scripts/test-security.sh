#!/bin/bash
set -euo pipefail

if [ ! -f .env ]; then
    echo "ERRO: .env não encontrado."
    exit 1
fi

set -a
source .env
set +a

: "${LDAP_ADMIN_PASSWORD:?}"
: "${LDAP_ALUNO_PASSWORD:?}"
: "${LDAP_PROFESSOR_PASSWORD:?}"
: "${KERBEROS_REALM:?}"
: "${ELASTICSEARCH_PASSWORD:?}"

ES_URL="https://localhost:${ELASTICSEARCH_PORT:-29200}"
CA="secrets/elasticsearch/runtime-certs/http-ca.crt"
TOPIC="validacao-seguranca-fase2-$$"
INDEX="enade-validacao-seguranca-$$"

cleanup() {
    docker compose exec -T kafka \
        /opt/kafka/bin/kafka-topics.sh \
        --bootstrap-server kafka:9092 \
        --command-config /etc/kafka/kafka-client.properties \
        --delete --topic "$TOPIC" >/dev/null 2>&1 || true

    curl -sS --cacert "$CA" \
        -u "elastic:${ELASTICSEARCH_PASSWORD}" \
        -X DELETE "$ES_URL/$INDEX" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "========== 1. CONTAINERS =========="
docker compose ps

echo
echo "========== 2. LDAP =========="
docker compose exec -T ldap \
    ldapwhoami -x -H ldap://localhost:389 \
    -D "uid=aluno,ou=usuarios,dc=enade,dc=local" \
    -w "$LDAP_ALUNO_PASSWORD"

docker compose exec -T ldap \
    ldapwhoami -x -H ldap://localhost:389 \
    -D "uid=professor,ou=usuarios,dc=enade,dc=local" \
    -w "$LDAP_PROFESSOR_PASSWORD"

echo "OK: autenticação LDAP"

echo
echo "========== 3. KERBEROS =========="
docker compose exec -T kerberos \
    kadmin.local -r "$KERBEROS_REALM" -q "getprinc aluno@$KERBEROS_REALM" \
    >/dev/null

docker compose exec -T kerberos \
    kadmin.local -r "$KERBEROS_REALM" -q "getprinc professor@$KERBEROS_REALM" \
    >/dev/null

docker compose exec -T kerberos \
    klist -kte /etc/security/keytabs/kafka.keytab

docker compose exec -T kerberos \
    klist -kte /etc/security/keytabs/elasticsearch.keytab

echo "OK: principals e keytabs"

echo
echo "========== 4. KAFKA SASL/GSSAPI =========="
docker compose exec -T kafka \
    /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server kafka:9092 \
    --command-config /etc/kafka/kafka-client.properties \
    --create --if-not-exists --topic "$TOPIC" \
    --partitions 1 --replication-factor 1

docker compose exec -T kafka \
    /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server kafka:9092 \
    --command-config /etc/kafka/kafka-client.properties \
    --describe --topic "$TOPIC"

echo "OK: Kafka autenticado"

echo
echo "========== 5. ELASTICSEARCH TLS =========="
curl -fsS --cacert "$CA" \
    -u "elastic:${ELASTICSEARCH_PASSWORD}" \
    "$ES_URL/_cluster/health"

echo
echo "OK: TLS e autenticação administrativa"

curl -fsS --cacert "$CA" \
    -u "elastic:${ELASTICSEARCH_PASSWORD}" \
    -X PUT "$ES_URL/$INDEX" >/dev/null

echo
echo "========== 6. SPNEGO E PERMISSOES =========="

docker compose exec -T \
    -e KERBEROS_REALM="$KERBEROS_REALM" \
    -e ALUNO_PASSWORD="$LDAP_ALUNO_PASSWORD" \
    -e PROFESSOR_PASSWORD="$LDAP_PROFESSOR_PASSWORD" \
    -e TEST_INDEX="$INDEX" \
    kerberos bash -s <<'REMOTE'
set -euo pipefail

ES="https://elasticsearch:9200"
CA="/etc/ssl/certs/enade-http-ca.crt"

export KRB5CCNAME=FILE:/tmp/krb5cc_security_test

test_user() {
    local user="$1"
    local password="$2"
    local expected_role="$3"

    echo "Testando SPNEGO: $user"

    kdestroy >/dev/null 2>&1 || true
    printf '%s\n' "$password" | kinit "$user@$KERBEROS_REALM"

    local auth
    auth=$(curl -fsS --negotiate -u : --cacert "$CA" \
        "$ES/_security/_authenticate")

    echo "$auth" | grep -q "\"username\":\"$user\""
    echo "$auth" | grep -q "\"$expected_role\""

    local read_status
    read_status=$(curl -sS --negotiate -u : --cacert "$CA" \
        -o /tmp/security-read.json -w '%{http_code}' \
        "$ES/$TEST_INDEX/_search")

    test "$read_status" = "200"
    echo "OK: $user consegue ler."

    local write_status
    write_status=$(curl -sS --negotiate -u : --cacert "$CA" \
        -o /tmp/security-write.json -w '%{http_code}' \
        -X PUT "$ES/$TEST_INDEX/_doc/$user?refresh=wait_for" \
        -H 'Content-Type: application/json' \
        -d '{"teste":"seguranca"}')

    if [ "$user" = "aluno" ]; then
        test "$write_status" = "403"
        echo "OK: aluno não pode escrever."
    else
        case "$write_status" in
            200|201) echo "OK: professor pode escrever." ;;
            *) echo "ERRO: professor recebeu HTTP $write_status"; exit 1 ;;
        esac
    fi
}

test_user aluno "$ALUNO_PASSWORD" enade_aluno
test_user professor "$PROFESSOR_PASSWORD" enade_professor

kdestroy >/dev/null 2>&1 || true
rm -f /tmp/krb5cc_security_test /tmp/security-read.json /tmp/security-write.json

echo "OK: SPNEGO e permissões"
REMOTE

echo
echo "========== RESULTADO =========="
echo "TODOS OS TESTES DE SEGURANCA PASSARAM."
