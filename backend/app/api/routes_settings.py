"""Privacy mode, model settings, and technical diagnostics report endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.cache import get_hardware_cache
from app.database.repository import NexusRepository
from app.schemas.chat import DiagnosticReport, PrivacySettingsPublic, PrivacySettingsUpdate
from app.services.diagnostics_service import build_diagnostic_report, get_privacy_settings_public

router = APIRouter()


@router.get("/settings/privacy", response_model=PrivacySettingsPublic)
async def get_privacy_settings() -> PrivacySettingsPublic:
    return await get_privacy_settings_public()


@router.put("/settings/privacy", response_model=PrivacySettingsPublic)
async def update_privacy_settings(update: PrivacySettingsUpdate) -> PrivacySettingsPublic:
    repo = NexusRepository()
    data = update.model_dump(exclude_none=True)
    for key, val in data.items():
        if key == "cloud_api_key" and val == "":
            repo.set_preference(key, "")
        else:
            repo.set_preference(key, val)
    if "privacy_redact_serials" in data:
        get_hardware_cache().invalidate()
    return await get_privacy_settings_public(repo)


@router.get("/diagnostics/report", response_model=DiagnosticReport)
async def get_diagnostics_report() -> DiagnosticReport:
    return await build_diagnostic_report()
