import json
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote, urlencode

import httpx

from app.activation.hmac import build_hmac_headers

PROJECTS_PATH = "/api/v1/integrations/dingtalk/projects"
WORK_ITEMS_PATH = "/api/v1/integrations/dingtalk/work-items"


class PmgoBackendError(RuntimeError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class PmgoBackendClient:
    def __init__(
        self,
        *,
        base_url: str,
        key_id: str,
        secret: str,
        timeout_seconds: float = 20,
        now_func: Callable[[], datetime] | None = None,
        nonce_factory: Callable[[], str] | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.key_id = key_id
        self.secret = secret
        self.timeout_seconds = timeout_seconds
        self.now_func = now_func or (lambda: datetime.now(timezone.utc))
        self.nonce_factory = nonce_factory
        self.http_client = http_client or httpx.Client(timeout=timeout_seconds)

    def list_projects(self) -> list[dict[str, Any]]:
        payload = self._request("GET", PROJECTS_PATH, None)
        items = payload.get("items", [])
        return items if isinstance(items, list) else []

    def create_work_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", WORK_ITEMS_PATH, payload)

    def upload_work_item_attachment(
        self,
        *,
        work_item_id: str,
        file_name: str,
        content: bytes,
        source_attachment_id: str,
    ) -> dict[str, Any]:
        path = f"{WORK_ITEMS_PATH}/{quote(work_item_id, safe='')}/attachments/upload"
        query = urlencode(
            {
                "fileName": file_name,
                "sourceAttachmentId": source_attachment_id,
            },
            quote_via=quote,
        )
        return self._request_bytes(
            "POST",
            f"{path}?{query}",
            content,
            content_type="application/octet-stream",
        )

    def _request(self, method: str, path: str, payload: dict[str, Any] | None) -> dict[str, Any]:
        body = (
            b""
            if payload is None
            else json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        )
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        return self._request_bytes(method, path, body, extra_headers=headers)

    def _request_bytes(
        self,
        method: str,
        path: str,
        body: bytes,
        *,
        content_type: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        if not self.base_url or not self.key_id or not self.secret:
            raise PmgoBackendError(
                "PMGO 后端集成配置缺失",
                details={"code": "PMGO_BACKEND_NOT_CONFIGURED"},
            )
        headers = build_hmac_headers(
            method=method,
            path=path,
            body=body,
            key_id=self.key_id,
            secret=self.secret,
            now=self.now_func(),
            nonce=self.nonce_factory() if self.nonce_factory is not None else None,
        ).as_dict()
        if extra_headers:
            headers.update(extra_headers)
        if content_type:
            headers["Content-Type"] = content_type
        try:
            response = self.http_client.request(
                method,
                f"{self.base_url}{path}",
                content=body,
                headers=headers,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise PmgoBackendError(
                "PMGO 后端返回错误",
                details={
                    "status_code": exc.response.status_code,
                    "response_text": exc.response.text[:500],
                },
            ) from exc
        except httpx.HTTPError as exc:
            raise PmgoBackendError("PMGO 后端请求失败", details={"error": str(exc)}) from exc

        try:
            envelope = response.json()
        except ValueError as exc:
            raise PmgoBackendError(
                "PMGO 后端响应不是 JSON",
                details={"response_text": response.text[:500]},
            ) from exc
        if envelope.get("code") not in (0, "0", None):
            raise PmgoBackendError(
                str(envelope.get("message") or "PMGO 后端业务错误"),
                details={"code": envelope.get("code"), "details": envelope.get("details")},
            )
        data = envelope.get("data", envelope)
        return data if isinstance(data, dict) else {}
