import httpx
from fastapi import APIRouter

from app.core.config import get_settings
from app.storage.db import check_database

router = APIRouter()


@router.get("/health")
def health() -> dict[str, object]:
    settings = get_settings()
    return {
        "ok": True,
        "service": "dingtalk-local-llm-agent-bot",
        "version": "0.1.0",
        "port": settings.port,
        "agent_framework": settings.agent_framework,
    }


@router.get("/ready")
def ready() -> dict[str, object]:
    settings = get_settings()
    return {
        "status": "ok",
        "database": check_database(settings.database_url),
        "langgraph": {
            "framework": settings.agent_framework,
            "checkpoint_mode": settings.langgraph_checkpoint_mode,
        },
        "ollama": check_ollama(settings.ollama_base_url, settings.ollama_model),
        "config": {
            "dingtalk_app_key_configured": bool(settings.dingtalk_app_key),
            "dingtalk_robot_code_configured": bool(settings.dingtalk_robot_code),
            "debug_routes_enabled": settings.security_allow_debug_routes,
        },
    }


def check_ollama(base_url: str, model: str) -> dict[str, object]:
    status: dict[str, object] = {
        "base_url": base_url,
        "model": model,
        "configured": bool(base_url and model),
        "ok": False,
    }
    if not base_url or not model:
        status["message"] = "ollama not configured"
        return status
    try:
        response = httpx.get(f"{base_url.rstrip('/')}/api/tags", timeout=2)
        response.raise_for_status()
    except Exception as exc:
        status["message"] = str(exc)
        return status
    status["ok"] = True
    return status
