#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

: "${SESSION_SECRET:=$(python -c 'import secrets; print(secrets.token_urlsafe(48))')}"
export SESSION_SECRET

printf '\n===== PYTHON SYNTAX =====\n'
python -m py_compile \
  src/api/main.py src/collector/enade_pipeline.py \
  src/streaming/producer.py src/streaming/consumer.py \
  tests/test_api.py tests/test_enade_pipeline.py tests/test_streaming_consumer.py

printf '\n===== PYTHON TESTS =====\n'
python -m pytest -q

printf '\n===== FRONTEND BUILD =====\n'
(
  cd frontend
  npm ci
  npm run build
)

printf '\n===== DOCKER COMPOSE CONFIG =====\n'
docker compose config -q

printf '\n===== LATEX / PAGE LIMIT =====\n'
if command -v pdflatex >/dev/null 2>&1 && command -v pdfinfo >/dev/null 2>&1; then
  BUILD_DIR="$(mktemp -d)"
  pdflatex -interaction=nonstopmode -halt-on-error \
    -output-directory="$BUILD_DIR" main.tex >/dev/null
  PAGES="$(pdfinfo "$BUILD_DIR/main.pdf" | awk '/^Pages:/ {print $2}')"
  echo "Páginas do relatório: $PAGES"
  if [[ -z "$PAGES" || "$PAGES" -gt 12 ]]; then
    echo "ERRO: o relatório excede o limite de 12 páginas ou não foi gerado." >&2
    exit 1
  fi
else
  echo "AVISO: pdflatex/pdfinfo indisponíveis; compilação não verificada."
fi

printf '\n===== SEGREDOS VERSIONADOS =====\n'
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  if git ls-files | grep -E '(^|/)\.env$|\.keytab$|\.jks$|\.keystore$|\.truststore$|\.p12$|\.pfx$|(^|/)secrets/' ; then
    echo "ERRO: arquivos sensíveis estão versionados." >&2
    exit 1
  fi
  git diff --check
  git status --short
else
  echo "AVISO: diretório sem metadados Git; verificação de arquivos versionados ignorada."
fi

echo "Pré-verificações locais concluídas. Testes integrados de falha, segurança e carga ainda devem ser executados no ambiente real."
