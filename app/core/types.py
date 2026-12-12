"""Shared domain enums and routing rules for PAS v2.2."""

from __future__ import annotations

from enum import StrEnum


class AreaLevel(StrEnum):
    VILLAGE = "VILLAGE"
    WARD = "WARD"
    COUNCIL = "COUNCIL"
    REGION = "REGION"
    NATIONAL = "NATIONAL"


AREA_LEVEL_NUMBER = {
    AreaLevel.VILLAGE: 1,
    AreaLevel.WARD: 2,
    AreaLevel.COUNCIL: 3,
    AreaLevel.REGION: 4,
    AreaLevel.NATIONAL: 5,
}


class UserRole(StrEnum):
    CITIZEN = "CITIZEN"
    VEO = "VEO"
    WEO = "WEO"
    COUNCIL_OFFICER = "COUNCIL_OFFICER"
    REGION_OFFICER = "REGION_OFFICER"
    NATIONAL_OFFICER = "NATIONAL_OFFICER"
    POLICE = "POLICE"
    AUDITOR = "AUDITOR"
    ADMIN = "ADMIN"


class Channel(StrEnum):
    WHATSAPP = "WHATSAPP"
    TELEGRAM = "TELEGRAM"
    USSD = "USSD"
    SMS = "SMS"
    VOICE = "VOICE"
    PWA = "PWA"
    WALK_IN = "WALK_IN"


class ComplaintStatus(StrEnum):
    RECEIVED = "RECEIVED"
    IN_PROGRESS = "IN_PROGRESS"
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    CLOSED_VERIFIED = "CLOSED_VERIFIED"
    REOPENED = "REOPENED"


class ComplaintCategory(StrEnum):
    WATER = "WATER"
    ROADS = "ROADS"
    HEALTH = "HEALTH"
    EDUCATION = "EDUCATION"
    ELECTRICITY = "ELECTRICITY"
    SECURITY = "SECURITY"
    LAND = "LAND"
    CORRUPTION = "CORRUPTION"
    AGRICULTURE = "AGRICULTURE"
    ENVIRONMENT = "ENVIRONMENT"
    OTHER = "OTHER"


class Priority(StrEnum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    EMERGENCY = "EMERGENCY"


class VerificationMethod(StrEnum):
    CITIZEN = "CITIZEN"
    VILLAGE_TRUTH_NETWORK = "VILLAGE_TRUTH_NETWORK"
    INDEPENDENT_REVIEWER = "INDEPENDENT_REVIEWER"
    TIMEOUT_AUTO = "TIMEOUT_AUTO"


class EvidenceKind(StrEnum):
    PHOTO = "PHOTO"
    VIDEO = "VIDEO"
    RECEIPT = "RECEIPT"
    DOCUMENT = "DOCUMENT"


class ProjectStatus(StrEnum):
    PLANNED = "PLANNED"
    ONGOING = "ONGOING"
    COMPLETED = "COMPLETED"
    HANDOVER = "HANDOVER"
    STALLED = "STALLED"
    SUSPENDED = "SUSPENDED"


class AssetType(StrEnum):
    WATER_POINT = "WATER_POINT"
    BOREHOLE = "BOREHOLE"
    BRIDGE = "BRIDGE"
    CLASSROOM = "CLASSROOM"
    CULVERT = "CULVERT"
    VILLAGE_ROAD = "VILLAGE_ROAD"
    OTHER = "OTHER"


class AssetCondition(StrEnum):
    WORKING = "WORKING"
    BROKEN = "BROKEN"
    DRY = "DRY"
    NEEDS_REPAIR = "NEEDS_REPAIR"


class FacilityType(StrEnum):
    DISPENSARY = "DISPENSARY"
    HEALTH_CENTRE = "HEALTH_CENTRE"
    PRIMARY_SCHOOL = "PRIMARY_SCHOOL"
    SECONDARY_SCHOOL = "SECONDARY_SCHOOL"
    OFFICE = "OFFICE"


class EmergencyType(StrEnum):
    FLOOD = "FLOOD"
    FIRE = "FIRE"
    ACCIDENT = "ACCIDENT"
    OUTBREAK = "OUTBREAK"
    OTHER = "OTHER"


class EmergencyStatus(StrEnum):
    OPEN = "OPEN"
    RESPONDING = "RESPONDING"
    RESOLVED = "RESOLVED"


class SubsidyType(StrEnum):
    FERTILIZER = "FERTILIZER"
    SEEDS = "SEEDS"
    FOOD_RELIEF = "FOOD_RELIEF"
    CASH_TRANSFER = "CASH_TRANSFER"
    OTHER = "OTHER"


class LandDisputeStatus(StrEnum):
    LOGGED = "LOGGED"
    REFERRED = "REFERRED"
    RESOLVED = "RESOLVED"


class SuggestionStatus(StrEnum):
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    ADOPTED = "ADOPTED"
    REJECTED = "REJECTED"


class AlertType(StrEnum):
    MONEY_WORK_MISMATCH = "MONEY_WORK_MISMATCH"
    DOC_REUSE = "DOC_REUSE"
    SILENT_AREA = "SILENT_AREA"
    SUBSIDY_GAP = "SUBSIDY_GAP"
    SLA_BREACH = "SLA_BREACH"
    BOTTLENECK = "BOTTLENECK"
    MISSING_REGISTER = "MISSING_REGISTER"
    REPEATED_ASSET_REPORT = "REPEATED_ASSET_REPORT"
    VERIFICATION_TIMEOUT = "VERIFICATION_TIMEOUT"
    # Government workflow notifications (recorded alerts, area-targeted).
    GOV_REPORT_SUBMITTED = "GOV_REPORT_SUBMITTED"
    GOV_REPORT_RECEIVED = "GOV_REPORT_RECEIVED"
    GOV_REPORT_RETURNED = "GOV_REPORT_RETURNED"
    GOV_REPORT_ESCALATED = "GOV_REPORT_ESCALATED"
    GOV_REPORT_CLOSED = "GOV_REPORT_CLOSED"
    GOV_ACTION_ASSIGNED = "GOV_ACTION_ASSIGNED"
    GOV_ACTION_DUE_SOON = "GOV_ACTION_DUE_SOON"
    GOV_ACTION_OVERDUE = "GOV_ACTION_OVERDUE"
    GOV_REVIEW_OVERDUE = "GOV_REVIEW_OVERDUE"
    GOV_VERIFICATION_REQUESTED = "GOV_VERIFICATION_REQUESTED"


class AlertSeverity(StrEnum):
    INFO = "INFO"
    SOFT = "SOFT"
    RED = "RED"


class AlertStatus(StrEnum):
    OPEN = "OPEN"
    UNDER_REVIEW = "UNDER_REVIEW"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"


class TransparencyLevel(StrEnum):
    L1_INTERNAL = "L1_INTERNAL"
    L2_AGGREGATE = "L2_AGGREGATE"
    L3_OWN_TICKETS = "L3_OWN_TICKETS"
    L4_OPEN_DATA = "L4_OPEN_DATA"


CATEGORY_ROUTING = {
    ComplaintCategory.WATER: "Water Utility (AUWSA/ruvuna za maji)",
    ComplaintCategory.ROADS: "TARURA / TANROADS",
    ComplaintCategory.CORRUPTION: "PCCB (secure channel)",
}


# ---------------------------------------------------------------------------
# Government System: institutional reporting and accountability workflow.
# One coherent lifecycle (see docs/gov/GOVERNMENT_ACCOUNTABILITY_WORKFLOW.md):
# a report originates at its administrative level, moves upward to the
# receiving authority derived from the five-level area hierarchy, is
# acknowledged, reviewed, answered, generates traceable corrective actions,
# escalates when necessary, and closes only after verified conditions.
# ---------------------------------------------------------------------------


class GovReportCategory(StrEnum):
    PERIODIC_PERFORMANCE = "PERIODIC_PERFORMANCE"
    INCIDENT = "INCIDENT"
    PROJECT_STATUS = "PROJECT_STATUS"
    SERVICE_STATUS = "SERVICE_STATUS"
    AUDIT_FINDING = "AUDIT_FINDING"
    RISK = "RISK"
    COMPLIANCE = "COMPLIANCE"
    OTHER = "OTHER"


class GovReportStatus(StrEnum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    RECEIVED = "RECEIVED"
    RETURNED_FOR_CORRECTION = "RETURNED_FOR_CORRECTION"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    ESCALATED = "ESCALATED"
    CLOSED = "CLOSED"


class GovReviewDecision(StrEnum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    REQUEST_CORRECTION = "REQUEST_CORRECTION"
    REFER_SPECIALIZED = "REFER_SPECIALIZED"


class GovReferralTarget(StrEnum):
    """Specialized oversight institutions for REFER_SPECIALIZED reviews."""
    POLICE = "POLICE"
    AUDITOR = "AUDITOR"


class GovResponseType(StrEnum):
    CLARIFICATION = "CLARIFICATION"
    EXPLANATION = "EXPLANATION"


class CorrectiveActionStatus(StrEnum):
    """Explanation/proposal/assignment/progress/verification are distinct
    states; completion is never a bare status change (evidence + authorized
    verification are enforced in the service layer)."""
    PROPOSED = "PROPOSED"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    AWAITING_VERIFICATION = "AWAITING_VERIFICATION"
    VERIFIED = "VERIFIED"


class GovEscalationType(StrEnum):
    UNREVIEWED_OVERDUE = "UNREVIEWED_OVERDUE"
    RESPONSE_OVERDUE = "RESPONSE_OVERDUE"
    ACTION_OVERDUE = "ACTION_OVERDUE"
    EVIDENCE_NOT_PROVIDED = "EVIDENCE_NOT_PROVIDED"
    EXCEEDS_AUTHORITY = "EXCEEDS_AUTHORITY"
    SERIOUS_ISSUE = "SERIOUS_ISSUE"
    SPECIALIST_REFERRAL = "SPECIALIST_REFERRAL"


class GovEscalationDecision(StrEnum):
    RESUME_REVIEW = "RESUME_REVIEW"
    RETURN_FOR_CORRECTION = "RETURN_FOR_CORRECTION"
    CLOSE = "CLOSE"


class GovEscalationStatus(StrEnum):
    PENDING = "PENDING"
    RESOLVED = "RESOLVED"
