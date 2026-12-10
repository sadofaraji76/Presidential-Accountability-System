"""Pydantic v2 schemas — the API-first contract of the system."""

from app.schemas.alert import AlertOut, AlertReviewIn
from app.schemas.area import AreaCreate, AreaOut
from app.schemas.asset import AssetCreate, AssetOut, AssetReportIn, AssetReportOut
from app.schemas.auth import RegisterIn, TokenOut, UserOut
from app.schemas.complaint import (
    AssignIn,
    ComplaintCreate,
    ComplaintOut,
    ComplaintTrackOut,
    OutcomeIn,
    PauseIn,
    ReopenIn,
    VerifyIn,
)
from app.schemas.contract import ContractCreate, ContractOut
from app.schemas.emergency import EmergencyCreate, EmergencyOut
from app.schemas.evidence import EvidenceIn, EvidenceOut
from app.schemas.guest_register import (
    EstablishmentCreate,
    EstablishmentOut,
    GuestSubmissionIn,
    GuestSubmissionOut,
)
from app.schemas.land_dispute import LandDisputeCreate, LandDisputeOut
from app.schemas.project import (
    FeedbackIn,
    MilestoneCreate,
    ProjectCreate,
    ProjectOut,
    ProjectUpdate,
    ProofOfLifeIn,
)
from app.schemas.service_status import FacilityCreate, FacilityOut, StatusReportIn, StatusReportOut
from app.schemas.subsidy import ConfirmationIn, DistributionCreate, DistributionOut
from app.schemas.suggestion import SuggestionCreate, SuggestionOut

__all__ = [
    "AlertOut",
    "AlertReviewIn",
    "AreaCreate",
    "AreaOut",
    "AssetCreate",
    "AssetOut",
    "AssetReportIn",
    "AssetReportOut",
    "AssignIn",
    "ComplaintCreate",
    "ComplaintOut",
    "ComplaintTrackOut",
    "ConfirmationIn",
    "ContractCreate",
    "ContractOut",
    "DistributionCreate",
    "DistributionOut",
    "EmergencyCreate",
    "EmergencyOut",
    "EstablishmentCreate",
    "EstablishmentOut",
    "EvidenceIn",
    "EvidenceOut",
    "FacilityCreate",
    "FacilityOut",
    "FeedbackIn",
    "GuestSubmissionIn",
    "GuestSubmissionOut",
    "LandDisputeCreate",
    "LandDisputeOut",
    "MilestoneCreate",
    "OutcomeIn",
    "PauseIn",
    "ProjectCreate",
    "ProjectOut",
    "ProjectUpdate",
    "ProofOfLifeIn",
    "RegisterIn",
    "ReopenIn",
    "StatusReportIn",
    "StatusReportOut",
    "SuggestionCreate",
    "SuggestionOut",
    "TokenOut",
    "UserOut",
    "VerifyIn",
]
