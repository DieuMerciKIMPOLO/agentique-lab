#!/usr/bin/env bash
# Smoke test d'intégration : stack complète par défaut (application +
# observabilité Grafana/Prometheus/Loki/Tempo/Collector), puis arrêt propre.
set -euo pipefail

cd "$(dirname "$0")/.."

API_URL="${API_URL:-http://localhost:8000}"
FRONTEND_URL="${FRONTEND_URL:-http://localhost:8080}"
PROMETHEUS_URL="${PROMETHEUS_URL:-http://localhost:9090}"
GRAFANA_URL="${GRAFANA_URL:-http://localhost:3000}"
LOKI_URL="${LOKI_URL:-http://localhost:3100}"
TEMPO_URL="${TEMPO_URL:-http://localhost:3200}"
ALLOY_URL="${ALLOY_URL:-http://localhost:12345}"
OTEL_HTTP_URL="${OTEL_HTTP_URL:-http://localhost:4318}"
TIMEOUT_SECONDS="${SMOKE_TIMEOUT_SECONDS:-240}"

cleanup() {
  local status=$?
  if [ "$status" -ne 0 ]; then
    echo "::group::État et logs Docker Compose (échec du smoke test)"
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
    sleep 3
  done
  echo "${name} disponible: ${url}"
}

echo "Validation Docker Compose"
docker compose config --quiet

echo "Build et démarrage de la stack complète"
docker compose up --build --detach

if ! wait_for_url "API health" "${API_URL}/api/health"; then
  echo "::group::Diagnostic backend (échec de l'attente de l'API)"
  docker compose ps || true
  docker compose logs --no-color --tail=120 backend postgres redis || true
  echo "::endgroup::"
  exit 1
fi
curl --fail --silent --show-error "${API_URL}/api/health" | grep -q '"status":"ok"'
curl --fail --silent --show-error "${API_URL}/metrics" | grep -q 'agentique_http_requests_total'
curl --fail --silent --show-error "${API_URL}/api/observability" | grep -q '"tracing"'

wait_for_url "Frontend" "${FRONTEND_URL}"
curl --fail --silent --show-error "${FRONTEND_URL}" | grep -qi 'agentique-lab'

wait_for_url "Prometheus" "${PROMETHEUS_URL}/-/healthy"
wait_for_url "Grafana" "${GRAFANA_URL}/api/health"
wait_for_url "Loki" "${LOKI_URL}/ready"
wait_for_url "Tempo" "${TEMPO_URL}/ready"
wait_for_url "Alloy" "${ALLOY_URL}/-/ready"

# Le collecteur OTLP répond 404 sur /, mais la connexion HTTP doit aboutir.
curl --silent --output /dev/null "${OTEL_HTTP_URL}/"
echo "Collecteur OpenTelemetry joignable: ${OTEL_HTTP_URL}"

deadline=$((SECONDS + TIMEOUT_SECONDS))
until curl --fail --silent --show-error \
  "${PROMETHEUS_URL}/api/v1/query?query=agentique_http_requests_total" | grep -q 'agentique_http_requests_total'; do
  if [ "$SECONDS" -ge "$deadline" ]; then
    echo "Prometheus n'a pas encore scrapé les métriques backend" >&2
    exit 1
  fi
  sleep 3
done
echo "Scrape Prometheus du backend vérifié."

echo "Smoke test réussi : application et observabilité répondent."
