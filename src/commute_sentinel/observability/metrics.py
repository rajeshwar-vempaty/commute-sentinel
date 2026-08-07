from prometheus_client import Counter, Gauge, Histogram

API_REQUESTS = Counter(
    "commute_sentinel_api_requests_total",
    "API requests",
    ["method", "path", "status"],
)
SOURCE_LATENCY = Histogram(
    "commute_sentinel_source_latency_seconds",
    "Source fetch latency",
    ["source"],
)
SOURCE_ERRORS = Counter(
    "commute_sentinel_source_errors_total",
    "Source errors",
    ["source", "category"],
)
FEED_AGE = Gauge(
    "commute_sentinel_feed_age_seconds",
    "Feed age",
    ["source"],
)
EVENTS_NORMALIZED = Counter(
    "commute_sentinel_events_normalized_total",
    "Normalized events",
    ["source"],
)
ASSESSMENTS = Counter(
    "commute_sentinel_assessments_total",
    "Assessments by risk level",
    ["risk_level"],
)
NOTIFICATIONS = Counter(
    "commute_sentinel_notifications_total",
    "Notifications",
    ["result"],
)
