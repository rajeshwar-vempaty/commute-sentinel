from enum import StrEnum


class EntityType(StrEnum):
    TRIP_UPDATE = "trip_update"
    TRIP_CANCELLATION = "trip_cancellation"
    VEHICLE_POSITION = "vehicle_position"
    SERVICE_ALERT = "service_alert"
    TRAFFIC_INCIDENT = "traffic_incident"
    WORK_ZONE = "work_zone"
    WEATHER_FORECAST = "weather_forecast"
    WEATHER_ALERT = "weather_alert"
    ROUTING_RESULT = "routing_result"
    SOURCE_HEALTH = "source_health"


class EventSeverity(StrEnum):
    UNKNOWN = "unknown"
    MINOR = "minor"
    MODERATE = "moderate"
    MAJOR = "major"
    SEVERE = "severe"
    CRITICAL = "critical"


class RiskLevel(StrEnum):
    NORMAL = "NORMAL"
    ELEVATED = "ELEVATED"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ReasonCode(StrEnum):
    TRIP_CANCELLED = "TRIP_CANCELLED"
    DELAY_EXCEEDS_BUFFER = "DELAY_EXCEEDS_BUFFER"
    TRANSFER_AT_RISK = "TRANSFER_AT_RISK"
    SERVICE_ALERT = "SERVICE_ALERT"
    TRAFFIC_INCIDENT = "TRAFFIC_INCIDENT"
    WORK_ZONE = "WORK_ZONE"
    WEATHER_ALERT = "WEATHER_ALERT"
    HIGH_PRECIPITATION = "HIGH_PRECIPITATION"
    PRIMARY_SOURCE_STALE = "PRIMARY_SOURCE_STALE"
    ROUTING_UNAVAILABLE = "ROUTING_UNAVAILABLE"
    NO_DISRUPTION = "NO_DISRUPTION"


class SourceKey(StrEnum):
    SF511_TRIP_UPDATES = "sf511_trip_updates"
    SF511_SERVICE_ALERTS = "sf511_service_alerts"
    SF511_VEHICLE_POSITIONS = "sf511_vehicle_positions"
    SF511_TRAFFIC = "sf511_traffic"
    SF511_WZDX = "sf511_wzdx"
    NWS_FORECAST = "nws_forecast"
    NWS_ALERTS = "nws_alerts"
    OTP = "otp"
    SYNTHETIC = "synthetic"


class SourceStatus(StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    INVALID_PAYLOAD = "invalid_payload"
    NO_RELEVANT_ENTITIES = "no_relevant_entities"


class TravelMode(StrEnum):
    TRANSIT = "transit"
    WALK = "walk"
    BIKE = "bike"
    CAR = "car"
    DRIVE_TO_TRANSIT = "drive_to_transit"


class NotificationChannel(StrEnum):
    CONSOLE = "console"
    WEBHOOK = "webhook"


class RecommendedAction(StrEnum):
    NO_ACTION = "no_action"
    LEAVE_EARLIER = "leave_earlier"
    DIFFERENT_DEPARTURE = "different_departure"
    ALTERNATE_AGENCY = "alternate_agency"
    DRIVE_TO_DIFFERENT_STATION = "drive_to_different_station"
    AVOID_CORRIDOR = "avoid_corridor"
    INCREASE_BUFFER = "increase_buffer"
    USE_FALLBACK = "use_fallback"


class DeliveryStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    SUPPRESSED = "suppressed"


class IngestionRunStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"
    FAILED = "failed"
