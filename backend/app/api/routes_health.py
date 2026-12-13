"""Health and Linux host capability endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

from app.hardware.capabilities import detect_capabilities
from app.schemas.hardware import CapabilityReport
from app.services.diagnostics_service import get_privacy_settings_public

router = APIRouter()


@router.get("/health")
async def health_check() -> dict:
    """Return service health, host platform summary, and active AI privacy mode."""
    caps = detect_capabilities()
    privacy = await get_privacy_settings_public()
    return {
        "status": "healthy",
        "service": "nexus-platform",
        "version": "1.0.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "os_platform": caps.os_platform,
        "is_linux": caps.is_linux,
        "distribution": caps.distribution,
        "architecture": caps.architecture,
        "ai_mode": privacy.ai_mode,
        "ollama_reachable": privacy.ollama_reachable,
        "external_transmission_active": privacy.external_transmission_active,
    }


@router.get("/capabilities", response_model=CapabilityReport)
def get_capabilities() -> CapabilityReport:
    """Inspect OS, distro, virtual filesystems, available CLI utilities, and privilege status."""
    return detect_capabilities()
