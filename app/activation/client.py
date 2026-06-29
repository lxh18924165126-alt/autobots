import json
from collections.abc import Callable
from datetime import datetime
from typing import Any
from urllib.parse import urljoin

import httpx

from app.activation.hmac import build_hmac_headers

PROJECTS_PATH = "/py/activecode/projects"
APPROVAL_REQUESTS_PATH = "/py/activecode/approval_requests"


class ActivationBackendError(RuntimeError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ActivationBackendClient:
    def __init__(
        self,
        *,
        base_url: str,
        key_id: str,
        secret: str,
        http_client: httpx.Client | None = None,
        now_func: Callable[[], datetime] | None = None,
        nonce_factory: Callable[[], str] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.key_id = key_id
        self.secret = secret
        self.http_client = http_client or httpx.Client(timeout=30)
        self.now_func = now_func
        self.nonce_factory = nonce_factory

    def list_projects(self) -> list[str]:
        payload = self._request("GET", PROJECTS_PATH, None)
        if isinstance(payload, list):
            return [str(item) for item in payload]
        if isinstance(payload, dict):
            candidates = (
                payload.get("projects")
                or payload.get("plugin_types")
                or payload.get("data")
            )
            if isinstance(candidates, list):
                return [str(item) for item in candidates]
        raise ActivationBackendError(
            "激活码系统项目列表响应格式不正确",
            details={"payload_type": type(payload).__name__},
        )

    def create_approval_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        response_payload = self._request("POST", APPROVAL_REQUESTS_PATH, payload)
        if not isinstance(response_payload, dict):
            raise ActivationBackendError("激活码系统审批响应格式不正确")
        return response_payload

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None,
    ) -> Any:
        if not self.base_url:
            raise ActivationBackendError("未配置激活码系统地址")
        body = b""
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        headers = build_hmac_headers(
            method=method,
            path=path,
            body=body,
            key_id=self.key_id,
            secret=self.secret,
            now=self.now_func() if self.now_func else None,
            nonce=self.nonce_factory() if self.nonce_factory else None,
        ).as_dict()
        headers["Content-Type"] = "application/json"
        response = self.http_client.request(
            method,
            urljoin(f"{self.base_url}/", path.lstrip("/")),
            headers=headers,
            content=body if payload is not None else None,
        )
        self._raise_for_status(response)
        try:
            return response.json()
        except ValueError as exc:
            raise ActivationBackendError("激活码系统响应不是 JSON") from exc

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            details: dict[str, Any] = {"status_code": exc.response.status_code}
            try:
                payload = exc.response.json()
            except ValueError:
                payload = None
            if isinstance(payload, dict):
                response_msg = payload.get("msg") or payload.get("message") or payload.get("error")
                if response_msg:
                    details["response_msg"] = str(response_msg)[:200]
            raise ActivationBackendError(
                "激活码系统请求失败",
                details=details,
            ) from exc
