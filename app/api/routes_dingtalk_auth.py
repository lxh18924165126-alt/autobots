import html
import json
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.dingtalk.contact import DingTalkContactClient
from app.dingtalk.errors import DingTalkApiError
from app.dingtalk.token import DingTalkAccessTokenClient
from app.dingtalk.user_auth import DingTalkUserAccessTokenClient
from app.storage.db import get_engine, init_database
from app.storage.repositories import (
    DingTalkAuthStateRepository,
    DingTalkUserAuthorizationRepository,
)

router = APIRouter(prefix="/dingtalk/auth")


class TodoAuthExchangeRequest(BaseModel):
    target_user_id: str
    state: str
    auth_code: str


def build_user_token_client(settings: Settings) -> DingTalkUserAccessTokenClient:
    return DingTalkUserAccessTokenClient(
        client_id=settings.dingtalk_app_key,
        client_secret=settings.dingtalk_app_secret,
    )


def build_contact_client(settings: Settings) -> DingTalkContactClient:
    token_client = DingTalkAccessTokenClient(
        app_key=settings.dingtalk_app_key,
        app_secret=settings.dingtalk_app_secret,
        refresh_skew_seconds=settings.dingtalk_access_token_refresh_skew_seconds,
    )
    return DingTalkContactClient(enterprise_access_token_getter=token_client.get_access_token)


@router.get("/todo/{target_user_id}", response_class=HTMLResponse)
def todo_auth_page(target_user_id: str) -> HTMLResponse:
    settings = get_settings()
    if target_user_id not in _approval_target_user_ids(settings):
        raise HTTPException(status_code=404, detail="target user not allowed")

    state = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=settings.approval_todo_auth_state_ttl_seconds)
    init_database(settings)
    engine = get_engine(settings.database_url)
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        DingTalkAuthStateRepository(session).create_state(
            state=state,
            target_user_id=target_user_id,
            scopes=settings.dingtalk_todo_auth_scopes,
            expires_at=expires_at,
        )

    return HTMLResponse(
        _render_todo_auth_page(
            settings=settings,
            target_user_id=target_user_id,
            state=state,
        )
    )


@router.post("/todo/exchange", response_class=HTMLResponse)
def exchange_todo_auth(payload: TodoAuthExchangeRequest) -> HTMLResponse:
    settings = get_settings()
    if payload.target_user_id not in _approval_target_user_ids(settings):
        raise HTTPException(status_code=404, detail="target user not allowed")

    init_database(settings)
    engine = get_engine(settings.database_url)
    now = datetime.now(timezone.utc)
    state_error: tuple[int, str] | None = None
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        state_repository = DingTalkAuthStateRepository(session)
        auth_state = state_repository.get_state(payload.state)
        if auth_state is None or auth_state.status != "PENDING":
            state_error = (400, "invalid auth state")
        elif auth_state.target_user_id != payload.target_user_id:
            state_repository.mark_failed(
                payload.state,
                error_message="auth state target mismatch",
            )
            state_error = (400, "auth state target mismatch")
        elif state_repository.is_expired(auth_state, now):
            state_repository.mark_expired(payload.state, error_message="auth state expired")
            state_error = (400, "auth state expired")
    if state_error is not None:
        raise HTTPException(status_code=state_error[0], detail=state_error[1])

    try:
        token_result = build_user_token_client(settings).exchange_auth_code(payload.auth_code)
        contact_client = build_contact_client(settings)
        current_user = contact_client.get_current_user(token_result.access_token)
        target_user = contact_client.get_user_by_user_id(payload.target_user_id)
    except DingTalkApiError as exc:
        with DingTalkAuthStateRepository.session_scope(engine) as session:
            DingTalkAuthStateRepository(session).mark_failed(
                payload.state,
                error_message=f"dingtalk api failed: {exc.code}",
            )
        raise HTTPException(
            status_code=502,
            detail="dingtalk authorization exchange failed",
        ) from exc
    if current_user.union_id != target_user.union_id:
        with DingTalkAuthStateRepository.session_scope(engine) as session:
            DingTalkAuthStateRepository(session).mark_failed(
                payload.state,
                error_message="authorized user does not match target user",
            )
        raise HTTPException(
            status_code=403,
            detail="authorized user does not match target user",
        )

    access_expires_at = now + timedelta(seconds=token_result.expire_in)
    refresh_expire_seconds = token_result.refresh_expire_in or 30 * 24 * 60 * 60
    refresh_expires_at = now + timedelta(seconds=refresh_expire_seconds)
    with DingTalkUserAuthorizationRepository.session_scope(engine) as session:
        DingTalkUserAuthorizationRepository(session).upsert_authorization(
            user_id=payload.target_user_id,
            union_id=current_user.union_id,
            open_id=current_user.open_id,
            corp_id=token_result.corp_id or settings.dingtalk_corp_id,
            scopes=settings.dingtalk_todo_auth_scopes,
            access_token=token_result.access_token,
            refresh_token=token_result.refresh_token,
            access_token_expires_at=access_expires_at,
            refresh_token_expires_at=refresh_expires_at,
            last_authorized_at=now,
        )
        DingTalkAuthStateRepository(session).mark_used(payload.state, used_at=now)

    return HTMLResponse(_render_auth_success_page(payload.target_user_id))


def _approval_target_user_ids(settings: Settings) -> set[str]:
    return {
        item.strip()
        for item in settings.approval_todo_target_user_ids.split(",")
        if item.strip()
    }


def _render_todo_auth_page(
    *,
    settings: Settings,
    target_user_id: str,
    state: str,
) -> str:
    sdk_url = _json_script_value(settings.dingtalk_open_auth_sdk_url)
    auth_request = _json_script_value(
        {
            "clientId": settings.dingtalk_app_key,
            "corpId": settings.dingtalk_corp_id,
            "rpcScope": settings.dingtalk_todo_auth_scopes,
            "fieldScope": "",
            "type": 0,
        }
    )
    target = html.escape(target_user_id)
    state_value = html.escape(state)
    target_json = _json_script_value(target_user_id)
    state_json = _json_script_value(state)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>钉钉个人待办授权</title>
</head>
<body>
  <main>
    <h1>钉钉个人待办授权</h1>
    <p>目标用户：{target}</p>
    <input type="hidden" name="state" value="{state_value}">
    <p id="auth-status">请在钉钉客户端内点击授权。</p>
    <p id="env-warning" hidden>
      当前页面未在钉钉客户端内打开，无法唤起钉钉授权组件。请回到机器人私聊消息，点击“授权创建个人待办”。
    </p>
    <button id="auth-button" type="button">授权创建个人待办</button>
    <script type="module">
      const sdkUrl = {sdk_url};
      const authRequest = {auth_request};
      const targetUserId = {target_json};
      const state = {state_json};
      window.todoAuthRequest = authRequest;
      const button = document.getElementById("auth-button");
      const statusEl = document.getElementById("auth-status");
      const warningEl = document.getElementById("env-warning");
      let openAuthModulePromise = null;
      const isDingTalkClient = /DingTalk/i.test(window.navigator.userAgent || "");
      if (!isDingTalkClient) {{
        warningEl.hidden = false;
        statusEl.textContent = "请在钉钉客户端内打开本页面后再授权。";
      }}

      async function loadOpenAuth() {{
        try {{
          openAuthModulePromise = openAuthModulePromise || import(sdkUrl);
          const module = await openAuthModulePromise;
          const openAuth = module.openAuth || module.default?.openAuth || module.default;
          if (typeof openAuth !== "function") {{
            throw new Error("钉钉授权组件加载失败：未找到 openAuth。");
          }}
          return openAuth;
        }} catch (error) {{
          openAuthModulePromise = null;
          throw error;
        }}
      }}

      async function exchangeAuthCode(authCode) {{
        const response = await fetch("/dingtalk/auth/todo/exchange", {{
          method: "POST",
          headers: {{"Content-Type": "application/json"}},
          body: JSON.stringify({{
            "target_user_id": targetUserId,
            "state": state,
            "auth_code": authCode
          }})
        }});
        const responseText = await response.text();
        if (!response.ok) {{
          throw new Error(responseText || `授权保存失败：${{response.status}}`);
        }}
        document.open();
        document.write(responseText);
        document.close();
      }}

      async function requestTodoAuth() {{
        if (!isDingTalkClient) {{
          statusEl.textContent = "当前浏览器不支持钉钉 openAuth，请回到钉钉客户端内打开授权链接。";
          return;
        }}
        button.disabled = true;
        statusEl.textContent = "正在加载钉钉授权组件...";
        try {{
          const openAuth = await loadOpenAuth();
          statusEl.textContent = "正在打开钉钉授权组件...";
          const result = await openAuth(authRequest);
          const authCode = result?.result?.authCode || result?.authCode;
          if (authCode) {{
            statusEl.textContent = "正在保存授权...";
            await exchangeAuthCode(authCode);
            return;
          }}
          statusEl.textContent = result?.status === "cancel"
            ? "已取消授权。"
            : "未获取到授权码，请重新点击授权。";
        }} catch (error) {{
          const message = error?.message || "";
          statusEl.textContent = message.includes("notInDingTalk")
            ? "当前环境不是钉钉客户端，无法完成授权。请回到钉钉客户端内打开授权链接。"
            : message.includes("Failed to fetch dynamically imported module")
              || message.includes("error loading dynamically imported module")
              || message.includes("钉钉授权组件加载失败")
              ? message.startsWith("钉钉授权组件加载失败")
                ? message
                : "钉钉授权组件加载失败，请检查网络后重试。"
              : message || "授权失败，请稍后重试。";
        }} finally {{
          button.disabled = false;
        }}
      }}

      button.addEventListener("click", requestTodoAuth);
    </script>
    <noscript>当前页面需要启用 JavaScript 才能打开钉钉授权组件。</noscript>
  </main>
</body>
</html>"""


def _render_auth_success_page(target_user_id: str) -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>授权成功</title>
</head>
<body>
  <main>
    <h1>授权成功</h1>
    <p>{html.escape(target_user_id)} 已完成个人待办授权，可以返回钉钉重试审批工具。</p>
  </main>
</body>
</html>"""


def _json_script_value(value: object) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")
