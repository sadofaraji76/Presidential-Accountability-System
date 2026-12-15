"""Register all PAS ORM tables; hardened core identity/area/audit models are retained."""
from app.models.area import Area
from app.models.audit import AuditLog
from app.models.user import User
from app.models.alert import Alert
from app.models.asset import Asset, AssetReport
from app.models.complaint import Complaint, ComplaintAction, ComplaintVerification, SLAPause
from app.models.channel_message import ChannelMessage
from app.models.contract import LocalContract
from app.models.emergency import EmergencyReport
from app.models.evidence import Evidence
from app.models.guest_register import Establishment, GuestRegisterSubmission
from app.models.institutional import (
    GovCorrectiveAction,
    GovEscalation,
    GovReport,
    GovReportEvent,
    GovResponse,
    GovReview,
)
from app.models.land_dispute import LandDispute
from app.models.project import Project, ProjectFeedback, ProjectMilestone, ProofOfLifeCheck
from app.models.service_status import Facility, ServiceStatusReport
from app.models.subsidy import SubsidyConfirmation, SubsidyDistribution
from app.models.suggestion import Suggestion
from app.models.vault import CitizenVault

__all__ = [name for name in globals() if not name.startswith("_")]
