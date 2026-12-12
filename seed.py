"""Demo seed: python -m app.seed

Creates the five-level hierarchy for two regions, staff and citizen accounts,
and realistic data in every module — including one project with an 80/30
money-vs-work mismatch so the red-flag radar has something to find.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.hashchain import record_audit
from app.core.security import hash_password
from app.core.types import (
    AssetCondition,
    AssetType,
    Channel,
    ComplaintCategory,
    EmergencyType,
    FacilityType,
    LandDisputeStatus,
    Priority,
    ProjectStatus,
    SubsidyType,
    SuggestionStatus,
    TransparencyLevel,
    VerificationMethod,
)
from app.core.vault import create_citizen_ref
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models import (
    Area,
    Asset,
    AssetReport,
    EmergencyReport,
    Establishment,
    Evidence,
    Facility,
    GuestRegisterSubmission,
    LandDispute,
    LocalContract,
    Project,
    ProjectFeedback,
    ProjectMilestone,
    ServiceStatusReport,
    SubsidyConfirmation,
    SubsidyDistribution,
    Suggestion,
    User,
)
from app.services import complaints as csvc
from app.services.alerts import run_detection

DEMO_PASSWORD = "Demo1234!"


def build_areas(db) -> dict[str, Area]:
    areas: dict[str, Area] = {}

    def add(code: str, name: str, level, parent: Area | None) -> Area:
        area = Area(code=code, name=name, level=level, parent_id=parent.id if parent else None)
        db.add(area)
        db.flush()
        areas[code] = area
        return area

    tz = add("TZ", "Tanzania", "NATIONAL", None)
    dodoma = add("REG-DOM", "Mkoa wa Dodoma", "REGION", tz)
    mwanza = add("REG-MWA", "Mkoa wa Mwanza", "REGION", tz)
    dcc = add("CC-DOM", "Halmashauri ya Dodoma", "COUNCIL", dodoma)
    ncc = add("CC-NYA", "Halmashauri ya Nyamagana", "COUNCIL", mwanza)
    kikuyu = add("WRD-KK", "Kikwakumbi", "WARD", dcc)  # Kikuyu Kaskazini area
    add("VIL-MTU", "Mtumba", "VILLAGE", kikuyu)
    chihanga = add("VIL-CHI", "Chihanga", "VILLAGE", kikuyu)
    makole = add("WRD-MKL", "Makole", "WARD", dcc)
    mtambani = add("VIL-MTB", "Mtambani", "VILLAGE", makole)
    nyamagana = add("WRD-NYA", "Nyamagana Kati", "WARD", ncc)
    add("VIL-MKLJ", "Mtaa wa Mkuyuni", "VILLAGE", nyamagana)
    _ = chihanga, mtambani  # reserved villages for expansion
    return areas


def build_users(db, areas) -> dict[str, User]:
    users: dict[str, User] = {}

    def add(name: str, phone: str, role: str, area: Area | None) -> User:
        user = User(
            full_name=name,
            phone=phone,
            role=role,
            area_id=area.id if area else None,
            hashed_password=hash_password(DEMO_PASSWORD),
        )
        db.add(user)
        db.flush()
        users[name] = user
        return user

    add("Admin Mfumo", "+255700000001", "ADMIN", None)
    # National officers must sit at the national area: the receiving-authority
    # check matches role AND area, so a region report only reaches national
    # review when an officer of role NATIONAL_OFFICER holds the national node.
    add("Nelly Nchini", "+255700000002", "NATIONAL_OFFICER", areas["TZ"])
    add("Robert Mkoa", "+255700000003", "REGION_OFFICER", areas["REG-DOM"])
    add("Diana Ded", "+255700000004", "COUNCIL_OFFICER", areas["CC-DOM"])
    add("William Weo", "+255700000005", "WEO", areas["WRD-KK"])
    add("Victor Veo", "+255700000006", "VEO", areas["VIL-MTU"])
    add("Pendo Polisi", "+255700000007", "POLICE", areas["WRD-KK"])
    add("Amina Auditor", "+255700000008", "AUDITOR", None)
    add("Juma Mwananchi", "+255710000001", "CITIZEN", areas["VIL-MTU"])
    add("Neema Mwalimu", "+255710000002", "CITIZEN", areas["VIL-MTU"])
    return users


def seed(db) -> None:
    now = datetime.now(UTC)
    areas = build_areas(db)
    users = build_users(db, areas)

    # ── Complaints in different states (Section 5 lifecycle) ────────────────
    ref = create_citizen_ref(db, "Juma Mwananchi", "+255710000001")
    c1 = csvc.create_complaint(
        db,
        title="Chimbiko la Mtumba limelahuka",
        description="Chimbiko la maji la kijiji kimetoka maji tatu siku.",
        category=ComplaintCategory.WATER,
        area_id=areas["VIL-MTU"].id,
        channel=Channel.WHATSAPP,
        vault_ref=ref,
        actor="citizen:Juma Mwananchi",
    )
    csvc.assign(db, c1, users["Victor Veo"], users["William Weo"])
    csvc.submit_outcome(
        db, c1, users["Victor Veo"],
        "Mabomba yanarekebishwa na maji yatarudi kesho asubuhi.",
    )
    csvc.verify(
        db, c1,
        method=VerificationMethod.VILLAGE_TRUTH_NETWORK,
        confirmed=True,
        verifier_name="VTN Mtumba (wanakijiji 5)",
        notes="Wanakijiji wamethibitisha maji yamerudi.",
    )

    c2 = csvc.create_complaint(
        db,
        title="Barabara ya Chihanga imeharibika",
        description="Sehemu ya barabara imefurika na hali ni hatari kwa wanafunzi.",
        category=ComplaintCategory.ROADS,
        area_id=areas["VIL-MTU"].id,
        channel=Channel.USSD,
        priority=Priority.HIGH,
        vault_ref=create_citizen_ref(db, "Neema Mwalimu", "+255710000002"),
        actor="citizen:Neema Mwalimu",
    )
    csvc.assign(db, c2, users["Victor Veo"], users["William Weo"])

    c3 = csvc.create_complaint(
        db,
        title="Duka la dawa la zahanati — dawa hazipo",
        description="Mwananchi amefika zahanati akapata dawa hazipo wiki mbili.",
        category=ComplaintCategory.HEALTH,
        area_id=areas["VIL-MTU"].id,
        channel=Channel.PWA,
        actor="citizen:unknown",
    )
    db.flush()

    # ── Projects: one healthy, one with an 80/30 red flag (7.2) ──────────
    p1 = Project(
        code="PRJ-2026-001", name="Ujenzi wa madarasa 6 Mtumba",
        area_id=areas["VIL-MTU"].id, status=ProjectStatus.ONGOING,
        budget=250_000_000, expenditure=120_000_000,
        physical_progress=48.0, funding_source="Force Account + LGDG",
        contractor="Kampuni ya Ujenzi K Ltd",
        planned_completion=(now + timedelta(days=120)).date(),
        transparency_level=TransparencyLevel.L1_INTERNAL,
        responsible_officer_id=users["Diana Ded"].id,
    )
    p2 = Project(
        code="PRJ-2026-002", name="Mradi wa maji safi Chihanga",
        area_id=areas["VIL-MTU"].id, status=ProjectStatus.ONGOING,
        budget=400_000_000, expenditure=320_000_000,
        physical_progress=30.0, funding_source="RWSSP",
        contractor="Maji Constructors Co.",
        planned_completion=(now + timedelta(days=60)).date(),
        transparency_level=TransparencyLevel.L2_AGGREGATE,
        responsible_officer_id=users["Diana Ded"].id,
    )
    db.add_all([p1, p2])
    db.flush()
    db.add(ProjectMilestone(project_id=p1.id, name="Kumaliza msingi",
                            due_date=(now - timedelta(days=30)).date(),
                            completed_at=now - timedelta(days=25),
                            progress_at_completion=20.0))
    db.add(ProjectMilestone(project_id=p1.id, name="Kumaliza ukuta",
                            due_date=(now + timedelta(days=20)).date()))
    db.add(ProjectFeedback(project_id=p1.id, rating=4,
                           comment="Kazi inaendelea vizuri kwa sasa."))
    db.add(ProjectFeedback(project_id=p2.id, rating=2,
                           comment="Kazi imesimama wiki nyingi."))
    db.flush()

    ev = Evidence(
        kind="PHOTO",
        file_hash="a" * 64,
        lat=-6.1630, lon=35.7516,
        captured_at=now,
        usable_until=now + timedelta(days=180),
        context="Picha ya maendeleo ya madarasa Mtumba",
        submitted_by_name="Victor Veo",
        project_id=p1.id,
    )
    db.add(ev)

    # ── Facilities & daily status (6C.1) ────────────────────────────────────
    f1 = Facility(code="FAC-DSP-MTU", name="Zahanati ya Mtumba",
                  facility_type=FacilityType.DISPENSARY, area_id=areas["VIL-MTU"].id)
    f2 = Facility(code="FAC-PS-MTU", name="Shule ya Msingi Mtumba",
                  facility_type=FacilityType.PRIMARY_SCHOOL, area_id=areas["VIL-MTU"].id)
    db.add_all([f1, f2])
    db.flush()
    db.add(ServiceStatusReport(facility_id=f1.id, report_date=now.date(), is_open=True,
                               staff_present=True, medicine_available=False,
                               water_available=True, electricity_available=True,
                               submitted_by_name="Victor Veo", note="Dawa za malaria zimeisha."))
    db.add(ServiceStatusReport(facility_id=f2.id, report_date=now.date(), is_open=True,
                               staff_present=True, medicine_available=True,
                               water_available=False, electricity_available=True,
                               submitted_by_name="Victor Veo"))

    # ── Small infrastructure assets (6C.2) ────────────────────────────────
    a1 = Asset(asset_code="AST-WP-001", name="Kioski ya maji Mtumba",
               asset_type=AssetType.WATER_POINT, condition=AssetCondition.DRY,
               area_id=areas["VIL-MTU"].id, lat=-6.1630, lon=35.7516,
               last_verified_at=now)
    a2 = Asset(asset_code="AST-BR-001", name="Daraja la mto Mtumba",
               asset_type=AssetType.BRIDGE, condition=AssetCondition.NEEDS_REPAIR,
               area_id=areas["VIL-MTU"].id, last_verified_at=now)
    db.add_all([a1, a2])
    db.flush()
    db.add(AssetReport(asset_id=a1.id, reported_by_name="Juma Mwananchi",
                       condition=AssetCondition.DRY, note="Kioski yamekauka wiki mbili.",
                       lat=-6.1630, lon=35.7516))

    # ── Guest registers (6B) ──────────────────────────────────────────────
    est = Establishment(name="Guest House Amani Mtumba", phone="+255720000001",
                        ward_id=areas["WRD-KK"].id)
    db.add(est)
    db.flush()
    db.add(GuestRegisterSubmission(
        establishment_id=est.id, register_date=now.date(),
        image_hash="b" * 64, lat=-6.1630, lon=35.7516,
        routed_ward_id=areas["WRD-KK"].id,
    ))

    # ── Subsidy with a gap (6C.3) ─────────────────────────────────────────
    sub = SubsidyDistribution(
        program="Mbolea ya Serikali 2026", subsidy_type=SubsidyType.FERTILIZER,
        item="Mbolea ya Urea 50kg", quantity=200, recipients_planned=200,
        recipients_reported=100, area_id=areas["VIL-MTU"].id,
        officer_id=users["Victor Veo"].id, distributed_at=now,
    )
    db.add(sub)
    db.flush()
    for _ in range(40):  # only 40 of 100 reported confirm receipt → gap
        db.add(SubsidyConfirmation(distribution_id=sub.id, confirmed=True,
                                   channel="USSD", confirmed_at=now))

    # ── Emergency, land dispute, contract, suggestion ────────────────────
    db.add(EmergencyReport(
        emergency_type=EmergencyType.FLOOD, area_id=areas["VIL-MTU"].id,
        description="Mto umefurika karibu na daraja la mto Mtumba.",
        reported_by_name="Juma Mwananchi",
    ))
    db.add(LandDispute(
        description="Mipaka ya shamba kati ya familia mbimekuwa na utata.",
        area_id=areas["VIL-MTU"].id, filed_by_name="Juma Mwananchi",
        status=LandDisputeStatus.LOGGED,
    ))
    db.add(LocalContract(
        title="Utengenezaji wa kisima Mtumba", contractor="Kampuni ya Maji B Ltd",
        amount=45_000_000, scope="Utengenezaji wa kisima na maji ya bomba 3",
        area_id=areas["WRD-KK"].id, awarded_at=now.date(), duration_days=90,
        transparency_level=TransparencyLevel.L2_AGGREGATE,
    ))
    db.add(Suggestion(
        title="Kabati la dawa la zahanati",
        body="Tungependa kabati maalumu ya kuhifadhia dawa za zahanati ili "
             "zisiharibike kwa joto.",
        area_id=areas["VIL-MTU"].id, submitted_by_name="Neema Mwalimu",
        submitted_by_id=users["Neema Mwalimu"].id, status=SuggestionStatus.SUBMITTED,
    ))
    db.flush()

    record_audit(db, actor="system:seed", action="DEMO_DATA_LOADED", entity="system",
                 payload={"regions": 2, "councils": 2, "wards": 3, "villages": 4})
    db.commit()

    # Run the predictive radar so demo alerts exist immediately.
    run_detection(db)

    print("✅ Demo data loaded.")
    print(f"   Users (password: {DEMO_PASSWORD}):")
    for name, user in users.items():
        print(f"   - {name:16s} {user.phone}  ({user.role})")
    print(f"   Complaints: {c1.reference}, {c2.reference}, {c3.reference}")
    print("   Run: uvicorn app.main:app --reload  →  http://localhost:8000/docs")


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Area).count() > 0:
            print("ℹ️  Database already seeded — skipping. Delete pas.db to reseed.")
            return
        seed(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
