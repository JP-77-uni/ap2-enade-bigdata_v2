#!/bin/sh
set -eu

: "${KERBEROS_REALM:=ENADE.LOCAL}"

KEYTAB="/etc/security/keytabs/api-reader.keytab"
PRINCIPAL="api-reader/api-reader@${KERBEROS_REALM}"

if [ ! -r "$KEYTAB" ]; then
    echo "ERRO: keytab de leitura da API não está acessível."
    exit 1
fi

echo "Obtendo ticket Kerberos da API de leitura..."
kinit -kt "$KEYTAB" "$PRINCIPAL"

exec "$@"
