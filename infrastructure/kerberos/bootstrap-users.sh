#!/bin/bash
set -euo pipefail

: "${KERBEROS_REALM:?KERBEROS_REALM não definida}"
: "${ALUNO_PASSWORD:?ALUNO_PASSWORD não definida}"
: "${PROFESSOR_PASSWORD:?PROFESSOR_PASSWORD não definida}"

ensure_user_principal() {
    local username="$1"
    local password="$2"
    local principal="${username}@${KERBEROS_REALM}"

    if kadmin.local -r "${KERBEROS_REALM}" \
        -q "getprinc ${principal}" 2>/dev/null |
        grep -q "Principal:"; then
        echo "Principal existente preservado: ${principal}"
    else
        kadmin.local -r "${KERBEROS_REALM}" \
            -q "addprinc -pw ${password} ${principal}" >/dev/null

        echo "Principal criado: ${principal}"
    fi
}

ensure_user_principal "aluno" "${ALUNO_PASSWORD}"
ensure_user_principal "professor" "${PROFESSOR_PASSWORD}"

echo "Provisionamento de usuários Kerberos concluído."
