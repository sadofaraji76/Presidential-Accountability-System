"""All PAS v1 API routers, integrated with the current hardened foundation."""
from fastapi import APIRouter
from app.api.v1.auth import router as auth_router
from app.api.v1.emergency_fast_call import router as emergency_fast_call_router
from app.api.v1 import alerts, areas, assets, audit, channels, complaints, contracts, emergencies, evidence, facilities, gov, guest_registers, land_disputes, projects, reports, subsidies, suggestions, whatsapp_meta

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(areas.router)
api_router.include_router(complaints.router)
api_router.include_router(projects.router)
api_router.include_router(evidence.router)
api_router.include_router(assets.router)
api_router.include_router(facilities.router)
api_router.include_router(guest_registers.router)
api_router.include_router(subsidies.router)
api_router.include_router(emergencies.router)
api_router.include_router(emergency_fast_call_router)
api_router.include_router(land_disputes.router)
api_router.include_router(contracts.router)
api_router.include_router(suggestions.router)
api_router.include_router(alerts.router)
api_router.include_router(reports.router)
api_router.include_router(gov.router)
api_router.include_router(audit.router)
api_router.include_router(channels.router)
api_router.include_router(whatsapp_meta.router)
