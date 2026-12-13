"""Technical observability and sanitized diagnostic report generation."""

from __future__ import annotations

from app.core.cache import get_hardware_cache
from app.core.config import get_settings
from app.core.logging import get_recent_logs
from app.database.repository import NexusRepository
from app.hardware.capabilities import detect_capabilities
from app.agents.providers import OllamaClient
from app.schemas.chat import DiagnosticReport, PrivacySettingsPublic


async def get_privacy_settings_public(repo: NexusRepository | None = None) -> PrivacySettingsPublic:
    """Return effective privacy & AI model configuration without exposing raw API keys."""
    settings = get_settings()
    r = repo or NexusRepository()

    ai_mode = r.get_preference("ai_mode", settings.ai_mode)
    ollama_url = r.get_preference("ollama_base_url", settings.ollama_base_url)
    ollama_model = r.get_preference("ollama_model", settings.ollama_model)
    cloud_consent = bool(r.get_preference("cloud_consent_granted", settings.cloud_consent_granted))
    cloud_provider = r.get_preference("cloud_provider", settings.cloud_provider)
    cloud_url = r.get_preference("cloud_base_url", settings.cloud_base_url)
    cloud_model = r.get_preference("cloud_model", settings.cloud_model)
    cloud_key = r.get_preference("cloud_api_key", settings.cloud_api_key)
    redact_serials = bool(r.get_preference("privacy_redact_serials", settings.privacy_redact_serials))

    ollama_ok, ollama_models = await OllamaClient(ollama_url, ollama_model).check_status()
    external_active = (ai_mode == "cloud") and cloud_consent and bool(cloud_key)

    return PrivacySettingsPublic(
        ai_mode=ai_mode,
        ollama_base_url=ollama_url,
        ollama_model=ollama_model,
        ollama_reachable=ollama_ok,
        ollama_models=ollama_models,
        cloud_consent_granted=cloud_consent,
        cloud_provider=cloud_provider,
        cloud_base_url=cloud_url,
        cloud_api_key_configured=bool(cloud_key),
        cloud_model=cloud_model,
        privacy_redact_serials=redact_serials,
        external_transmission_active=external_active,
    )


async def build_diagnostic_report(repo: NexusRepository | None = None) -> DiagnosticReport:
    """Generate sanitized diagnostics report for export and technical observability."""
    r = repo or NexusRepository()
    privacy = await get_privacy_settings_public(r)
    caps = detect_capabilities()
    tool_logs = r.list_tool_logs(limit=50)
    logs = get_recent_logs(limit=80)
    cache_keys = get_hardware_cache().snapshot_keys()
    db_stats = r.get_stats()

    health = "healthy" if caps.is_linux or caps.os_platform else "degraded"
    report = DiagnosticReport(
        health_status=health,
        privacy_mode=privacy,
        capabilities=caps.model_dump(),
        recent_tool_executions=tool_logs,
        recent_logs=logs,
        cache_keys=cache_keys,
        database_stats=db_stats,
    )
    r.save_diagnostic_report(health, report.model_dump())
    return report
