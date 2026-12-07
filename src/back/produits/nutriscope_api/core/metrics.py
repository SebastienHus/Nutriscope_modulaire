"""Métriques Prometheus exposées sur ``/metrics`` (cible ``api:8000`` de ``monitoring/prometheus/prometheus.yml``).

**Ne pas renommer ces métriques ni leurs labels** : les alertes (``monitoring/prometheus/alerts.yml``)
et le tableau de bord Grafana (``llm-stack.json``) les interrogent par leur nom. Un renommage ne
provoque aucune erreur : les courbes et les alertes deviennent simplement vides.

Le label ``path`` est le **gabarit** de la route (``/api/v1/products/{code}``), jamais l'URL
réelle : sinon chaque code-barres créerait sa propre série.
"""

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter(
    "http_requests_total", "Requêtes HTTP reçues", ["method", "path", "status"]
)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds",
    "Durée des requêtes HTTP",
    ["method", "path"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120),
)
LLM_REQUESTS = Counter(
    "llm_requests_total", "Appels à l'assistant", ["model", "outcome"]
)
LLM_LATENCY = Histogram(
    "llm_request_duration_seconds",
    "Durée des réponses de l'assistant",
    ["model"],
    buckets=(0.5, 1, 2, 5, 10, 20, 40, 80, 120),
)
LLM_TOKENS = Counter(
    "llm_generated_tokens_total", "Tokens générés par le modèle de l'assistant", ["model"]
)
LLM_IN_PROGRESS = Gauge(
    "llm_requests_in_progress", "Questions à l'assistant en cours (au-delà de 1 : file d'attente)", ["model"]
)

# Routes exclues des métriques HTTP et des logs de requête : bruit inutile dans Prometheus et Loki
UNOBSERVED_PATHS = frozenset({"/metrics", "/health/live", "/health/ready"})
