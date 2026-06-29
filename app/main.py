import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import (
    routes_activation_code,
    routes_contacts,
    routes_debug,
    routes_dingtalk,
    routes_dingtalk_auth,
    routes_dingtalk_todo,
    routes_downloads,
    routes_health,
    routes_pmgo,
    routes_robot,
)
from app.core.config import get_settings
from app.core.errors import BotError
from app.core.logging import setup_logging
from app.workers.task_runner import create_installer_build_runners


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        if os.getenv("PYTEST_DISABLE_INSTALLER_RUNNERS") == "1":
            installer_build_runners = []
        else:
            installer_build_runners = create_installer_build_runners(settings)
        application.state.installer_build_runners = installer_build_runners
        for installer_build_runner in installer_build_runners:
            installer_build_runner.start()
        try:
            yield
        finally:
            for installer_build_runner in reversed(installer_build_runners):
                await installer_build_runner.stop()

    application = FastAPI(title="钉钉本地 LLM Agent 机器人", version="0.1.0", lifespan=lifespan)
    application.include_router(routes_health.router)
    application.include_router(routes_robot.router)
    application.include_router(routes_robot.proxy_router)
    application.include_router(routes_downloads.router)
    application.include_router(routes_activation_code.router)
    application.include_router(routes_contacts.router)
    application.include_router(routes_dingtalk.router)
    application.include_router(routes_dingtalk_auth.router)
    application.include_router(routes_dingtalk_todo.router)
    application.include_router(routes_dingtalk_todo.auth_compat_router)
    application.include_router(routes_pmgo.router)
    application.include_router(routes_debug.router)

    @application.exception_handler(BotError)
    async def bot_error_handler(_request: Request, exc: BotError) -> JSONResponse:
        return JSONResponse(status_code=400, content=exc.to_dict())

    return application


app = create_app()
