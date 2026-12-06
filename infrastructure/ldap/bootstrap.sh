#!/bin/bash
set -euo pipefail

LDAP_URL="ldap://ldap:389"
BASE_DN="dc=enade,dc=local"
ADMIN_DN="cn=admin,${BASE_DN}"

: "${LDAP_ADMIN_PASSWORD:?LDAP_ADMIN_PASSWORD não definida}"
: "${LDAP_ALUNO_PASSWORD:?LDAP_ALUNO_PASSWORD não definida}"
: "${LDAP_PROFESSOR_PASSWORD:?LDAP_PROFESSOR_PASSWORD não definida}"

ensure_entry() {
    local dn="$1"

    if ldapsearch -LLL -x -H "${LDAP_URL}" \
        -D "${ADMIN_DN}" -w "${LDAP_ADMIN_PASSWORD}" \
        -b "${dn}" -s base dn >/dev/null 2>&1; then
        echo "Já existe: ${dn}"
    else
        echo "Criando: ${dn}"
        ldapadd -x -H "${LDAP_URL}" \
            -D "${ADMIN_DN}" -w "${LDAP_ADMIN_PASSWORD}"
    fi
}

ensure_entry "${BASE_DN}" <<EOF_LDIF
dn: ${BASE_DN}
objectClass: top
objectClass: dcObject
objectClass: organization
dc: enade
o: ENADE
EOF_LDIF

ensure_entry "ou=usuarios,${BASE_DN}" <<EOF_LDIF
dn: ou=usuarios,${BASE_DN}
objectClass: organizationalUnit
ou: usuarios
EOF_LDIF

ensure_entry "ou=grupos,${BASE_DN}" <<EOF_LDIF
dn: ou=grupos,${BASE_DN}
objectClass: organizationalUnit
ou: grupos
EOF_LDIF

ensure_entry "uid=aluno,ou=usuarios,${BASE_DN}" <<EOF_LDIF
dn: uid=aluno,ou=usuarios,${BASE_DN}
objectClass: top
objectClass: person
objectClass: organizationalPerson
objectClass: inetOrgPerson
uid: aluno
sn: Aluno
cn: Usuario Aluno
userPassword: ${LDAP_ALUNO_PASSWORD}
EOF_LDIF

ensure_entry "uid=professor,ou=usuarios,${BASE_DN}" <<EOF_LDIF
dn: uid=professor,ou=usuarios,${BASE_DN}
objectClass: top
objectClass: person
objectClass: organizationalPerson
objectClass: inetOrgPerson
uid: professor
sn: Professor
cn: Usuario Professor
userPassword: ${LDAP_PROFESSOR_PASSWORD}
EOF_LDIF

ensure_entry "cn=aluno,ou=grupos,${BASE_DN}" <<EOF_LDIF
dn: cn=aluno,ou=grupos,${BASE_DN}
objectClass: top
objectClass: groupOfNames
cn: aluno
member: uid=aluno,ou=usuarios,${BASE_DN}
EOF_LDIF

ensure_entry "cn=professor,ou=grupos,${BASE_DN}" <<EOF_LDIF
dn: cn=professor,ou=grupos,${BASE_DN}
objectClass: top
objectClass: groupOfNames
cn: professor
member: uid=professor,ou=usuarios,${BASE_DN}
EOF_LDIF

echo "Bootstrap LDAP concluído."
