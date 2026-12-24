#!/usr/bin/env bash
# Smoke test d'intégration : construit et démarre la stack Docker Compose,
# attend l'API, vérifie le frontend, puis arrête proprement les conteneurs.
set -euo pipefail

cd "$(dirname "$0")/.."

API_URL="${API_URL:-http://localhost:8000}"
FRONTEND_URL="${FRONTEND_URL:-http://localhost:8080}"
TIMEOUT_SECONDS="${SMOKE_TIMEOUT_SECONDS:-90}"

cleanup() {
  local status=$?
  if [ "$status" -ne 0 ]; then
    echo "::group::Logs Docker Compose (échec du smoke test)"
    docker compose ps || true
    docker compose logs --no-color --tail=200 || true
    echo "::endgroup::"
  fi
  docker compose down --volumes --remove-orphans >/dev/null 2>&1 || true
  exit "$status"
}
trap cleanup EXIT

wait_for_url() {
  local name="$1"
  local url="$2"
  local deadline=$((SECONDS + TIMEOUT_SECONDS))
  until curl --fail --silent --show-error "$url" >/dev/null; do
    if [ "$SECONDS" -ge "$deadline" ]; then
      echo "Timeout après ${TIMEOUT_SECONDS}s en attendant ${name}: ${url}" >&2
      return 1
    fi
    sleep 2
  done
  echo "${name} disponible: ${url}"
}

echo "Validation Docker Compose"
docker compose config --quiet

echo "Build et démarrage de la stack"
docker compose up --build --detach

wait_for_url "API health" "${API_URL}/api/health"
curl --fail --silent --show-error "${API_URL}/api/health" | grep -q '"status":"ok"'

wait_for_url "Frontend" "${FRONTEND_URL}"
curl --fail --silent --show-error "${FRONTEND_URL}" | grep -qi 'agentique-lab'

echo "Smoke test réussi : API et frontend répondent."
