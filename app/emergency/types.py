"""Emergency incident domain values."""

from enum import StrEnum


class EmergencyIncidentType(StrEnum):
    SUSPECTED_KIDNAPPING = "SUSPECTED_KIDNAPPING"


class EmergencyIncidentStatus(StrEnum):
    RECEIVED = "RECEIVED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    ASSIGNED = "ASSIGNED"
    RESPONDING = "RESPONDING"
    RESOLVED = "RESOLVED"
    FALSE_ALARM = "FALSE_ALARM"
    CANCELLED = "CANCELLED"
    UNABLE_TO_LOCATE = "UNABLE_TO_LOCATE"


class AlertDeliveryStatus(StrEnum):
    NOT_CONFIGURED = "NOT_CONFIGURED"
    PENDING = "PENDING"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
