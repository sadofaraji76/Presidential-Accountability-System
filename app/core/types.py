"""Shared domain enums for the PAS backend."""

from enum import StrEnum


class AreaLevel(StrEnum):
    VILLAGE = "VILLAGE"
    WARD = "WARD"
    COUNCIL = "COUNCIL"
    REGION = "REGION"
    NATIONAL = "NATIONAL"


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
