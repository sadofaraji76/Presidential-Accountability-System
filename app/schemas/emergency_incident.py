"""Request and response contracts for the public Emergency Fast Call."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class EmergencyActivationIn(BaseModel):
    incident_type: Literal["SUSPECTED_KIDNAPPING"] = "SUSPECTED_KIDNAPPING"
    phone_number: str | None = Field(default=None, min_length=7, max_length=32)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_consent: bool = False

    @model_validator(mode="after")
    def require_consent_for_location(self):
        if (self.latitude is not None or self.longitude is not None) and not self.location_consent:
            raise ValueError("Location coordinates require explicit location_consent")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be supplied together")
        return self


class EmergencyActivationOut(BaseModel):
    reference: str
    incident_type: str
    status: str
    activated_at: datetime
    delivery_status: str
    location_received: bool
    duplicate_of: str | None = None
    message: str


class EmergencyIncidentOut(BaseModel):
    reference: str
    incident_type: str
    status: str
    activated_at: datetime
    acknowledged_at: datetime | None = None
    assigned_at: datetime | None = None
    responding_at: datetime | None = None
    resolved_at: datetime | None = None
    delivery_status: str
    assigned_unit: str | None = None


class IncidentTransitionIn(BaseModel):
    status: Literal["ACKNOWLEDGED", "ASSIGNED", "RESPONDING", "RESOLVED", "FALSE_ALARM", "UNABLE_TO_LOCATE"]
    note: str = Field(min_length=10, max_length=2000)
    assigned_unit: str | None = Field(default=None, max_length=160)


class AccidentalCancelIn(BaseModel):
    reason: str = Field(min_length=10, max_length=500)


class TelecomAssistanceIn(BaseModel):
    provider_reference: str | None = Field(default=None, max_length=200)
    legal_authority_reference: str = Field(min_length=4, max_length=300)


class DeliveryConfirmationIn(BaseModel):
    delivered: bool
    provider_reference: str = Field(min_length=1, max_length=200)
