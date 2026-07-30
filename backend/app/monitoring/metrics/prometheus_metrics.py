from fastapi import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

waf_requests_total = Counter(
    "waf_requests_total",
    "Total number of requests processed by the Agent WAF gateway",
    ["decision"],
)

waf_risk_score = Histogram(
    "waf_risk_score",
    "Distribution of computed risk scores for processed requests",
    buckets=(0, 5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100),
)

waf_request_duration_seconds = Histogram(
    "waf_request_duration_seconds",
    "Time taken to evaluate and process a request through the WAF pipeline",
)

waf_rule_violations_total = Counter(
    "waf_rule_violations_total",
    "Total number of rule violations detected",
    ["rule_type"],
)

waf_rate_limit_exceeded_total = Counter(
    "waf_rate_limit_exceeded_total",
    "Total number of requests rejected due to rate limiting",
)


def get_metrics_response() -> Response:
    """Render current Prometheus metrics as a text/plain response suitable
    for a GET /metrics endpoint scraped by Prometheus.
    """
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
