"""FastAPI router registration for NEXUS."""

from fastapi import APIRouter

from app.api.routes_chat import router as chat_router
from app.api.routes_hardware import router as hardware_router
from app.api.routes_health import router as health_router
from app.api.routes_settings import router as settings_router
from app.api.routes_tools import router as tools_router

api_router = APIRouter(prefix="/api")
api_router.include_router(health_router, tags=["health"])
api_router.include_router(hardware_router, tags=["hardware"])
api_router.include_router(tools_router, tags=["tools"])
api_router.include_router(chat_router, tags=["chat"])
api_router.include_router(settings_router, tags=["settings"])
