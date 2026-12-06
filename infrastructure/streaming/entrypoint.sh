#!/bin/sh
set -eu

: "${KERBEROS_REALM:=ENADE.LOCAL}"

KEYTAB="/etc/security/keytabs/api.keytab"
PRINCIPAL="api/api@${KERBEROS_REALM}"

if [ ! -r "$KEYTAB" ]; then
    echo "ERRO: keytab da API não está acessível."
    exit 1
fi

echo "Obtendo ticket Kerberos para o serviço de integração..."
kinit -kt "$KEYTAB" "$PRINCIPAL"

klist

exec "$@"
