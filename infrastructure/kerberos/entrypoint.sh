#!/bin/bash
set -euo pipefail

REALM="${KERBEROS_REALM}"
DB_DIR="/var/lib/krb5kdc"
KEYTAB_DIR="/etc/security/keytabs"

mkdir -p "$DB_DIR" "$KEYTAB_DIR" /etc/krb5kdc

cat > /etc/krb5kdc/kdc.conf <<KDC
[kdcdefaults]
    kdc_ports = 750,88

[realms]
    ${REALM} = {
        database_name = ${DB_DIR}/principal
        admin_keytab = /etc/krb5kdc/kadm5.keytab
        acl_file = /etc/krb5kdc/kadm5.acl
        key_stash_file = ${DB_DIR}/stash
        kdc_ports = 750,88
        max_life = 10h
        max_renewable_life = 7d
        default_principal_flags = +preauth
    }
KDC

cat > /etc/krb5kdc/kadm5.acl <<ACL
*/admin@${REALM} *
ACL

chmod 600 /etc/krb5kdc/kdc.conf /etc/krb5kdc/kadm5.acl

if [ ! -s "${DB_DIR}/principal" ] || [ ! -s "${DB_DIR}/stash" ]; then
    echo "Inicializando banco Kerberos para ${REALM}..."

    rm -f "${DB_DIR}/principal" \
          "${DB_DIR}/principal.kadm5" \
          "${DB_DIR}/principal.kadm5.lock" \
          "${DB_DIR}/principal.ok" \
          "${DB_DIR}/stash"

    kdb5_util create -s -P "${KERBEROS_KDC_PASSWORD}" -r "${REALM}"
fi

test -s "${DB_DIR}/principal"
test -s "${DB_DIR}/stash"

create_principal() {
    local principal="$1"

    if ! kadmin.local -q "getprinc ${principal}" 2>/dev/null |
        grep -q "Principal:"; then
        kadmin.local -q "addprinc -randkey ${principal}"
    fi
}

ensure_keytab() {
    local principal="$1"
    local filename="$2"
    local filepath="${KEYTAB_DIR}/${filename}"

    if [ -s "$filepath" ]; then
        if ! klist -kte "$filepath" | grep -Fq "$principal"; then
            echo "ERRO: keytab existente não contém ${principal}: ${filepath}"
            exit 1
        fi
        echo "Keytab existente preservado: ${filename}"
    else
        echo "Criando keytab: ${filename}"
        kadmin.local -q "ktadd -k ${filepath} ${principal}"
    fi
}

create_principal "kafka/kafka@${REALM}"
create_principal "HTTP/elasticsearch@${REALM}"
create_principal "api/api@${REALM}"
create_principal "api-reader/api-reader@${REALM}"

ensure_keytab "kafka/kafka@${REALM}" "kafka.keytab"
ensure_keytab "HTTP/elasticsearch@${REALM}" "elasticsearch.keytab"
ensure_keytab "api/api@${REALM}" "api.keytab"
ensure_keytab "api-reader/api-reader@${REALM}" "api-reader.keytab"

# Kafka e Elasticsearch executam como UID 1000.
chown 1000:1000 "${KEYTAB_DIR}/kafka.keytab"
chown 1000:0 "${KEYTAB_DIR}/elasticsearch.keytab"
chmod 0400 "${KEYTAB_DIR}/kafka.keytab"
chmod 0400 "${KEYTAB_DIR}/elasticsearch.keytab"

# A API executa com UID 1001 e acesso exclusivo ao seu keytab.
chown 1001:1001 "${KEYTAB_DIR}/api.keytab"
chown 1002:1002 "${KEYTAB_DIR}/api-reader.keytab"
chmod 0400 "${KEYTAB_DIR}/api-reader.keytab"
chmod 0400 "${KEYTAB_DIR}/api.keytab"

echo "Principals e keytabs verificados sem rotacionar chaves existentes."

exec krb5kdc -n
