"""Alert schemas — AI/rule alerts are invitations to review, never accusations."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.types import AlertSeverity, AlertStatus, AlertType


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    alert_type: AlertType
    severity: AlertSeverity
    status: AlertStatus
    title: str
    message: str
    entity: str
    entity_id: int | None
    area_id: int | None
    confidence: float
    detected_at: datetime
    reviewed_by_id: int | None
    reviewed_at: datetime | None
    review_note: str


class AlertReviewIn(BaseModel):
    """Human decision — required before an alert drives any action."""

    status: AlertStatus
    note: str = Field(min_length=10, max_length=3000,
                      description="Written decision: why this alert is resolved/dismissed")

    @field_validator("status")
    @classmethod
    def not_open(cls, v: AlertStatus) -> AlertStatus:
        if v == AlertStatus.OPEN:
            raise ValueError("Hali ya ukaguzi haiwezi kubakia OPEN — chagua maamuzi.")
        return v
