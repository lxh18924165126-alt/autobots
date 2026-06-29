from collections import OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from app.dingtalk.errors import DingTalkApiError
from app.dingtalk.user_auth import _raise_for_api_error

CURRENT_USER_URL = "https://api.dingtalk.com/v1.0/contact/users/me"
USER_DETAIL_URL = "https://oapi.dingtalk.com/topapi/v2/user/get"
DEPARTMENT_LISTSUB_URL = "https://oapi.dingtalk.com/topapi/v2/department/listsub"
USER_LISTSIMPLE_URL = "https://oapi.dingtalk.com/topapi/user/listsimple"


@dataclass(frozen=True)
class DingTalkCurrentUser:
    union_id: str
    open_id: str | None = None
    nick: str | None = None


@dataclass(frozen=True)
class DingTalkEnterpriseUser:
    user_id: str
    union_id: str | None = None
    name: str | None = None


class DingTalkContactClient:
    def __init__(
        self,
        *,
        enterprise_access_token_getter: Callable[[], str] | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.enterprise_access_token_getter = enterprise_access_token_getter
        self.http_client = http_client or httpx.Client(timeout=30)

    def get_current_user(self, access_token: str) -> DingTalkCurrentUser:
        response = self.http_client.get(
            CURRENT_USER_URL,
            headers={"x-acs-dingtalk-access-token": access_token},
        )
        payload = _raise_for_api_error(response)
        union_id = payload.get("unionId") or payload.get("unionid")
        if not union_id:
            raise DingTalkApiError(
                code="DINGTALK_CONTACT_PAYLOAD_ERROR",
                message="钉钉当前用户响应缺少 unionId",
            )
        return DingTalkCurrentUser(
            union_id=str(union_id),
            open_id=payload.get("openId") or payload.get("openid"),
            nick=payload.get("nick"),
        )

    def get_user_by_user_id(self, user_id: str) -> DingTalkEnterpriseUser:
        if self.enterprise_access_token_getter is None:
            raise DingTalkApiError(
                code="DINGTALK_TOKEN_GETTER_MISSING",
                message="缺少企业 accessToken 获取器",
            )
        response = self.http_client.post(
            USER_DETAIL_URL,
            params={"access_token": self.enterprise_access_token_getter()},
            json={"userid": user_id, "language": "zh_CN"},
        )
        payload = _raise_for_api_error(response)
        result = payload.get("result")
        if not isinstance(result, dict):
            result = {}
        union_id = _get_first(result, "unionid", "unionId")
        returned_user_id = _get_first(result, "userid", "userId") or user_id
        if not union_id:
            raise DingTalkApiError(
                code="DINGTALK_CONTACT_PAYLOAD_ERROR",
                message="钉钉用户详情响应缺少 unionId",
            )
        return DingTalkEnterpriseUser(
            user_id=str(returned_user_id),
            union_id=str(union_id),
            name=_get_first(result, "name"),
        )

    def list_enterprise_users(self, *, root_dept_id: int = 1) -> list[DingTalkEnterpriseUser]:
        if self.enterprise_access_token_getter is None:
            raise DingTalkApiError(
                code="DINGTALK_TOKEN_GETTER_MISSING",
                message="缺少企业 accessToken 获取器",
            )

        users: OrderedDict[str, DingTalkEnterpriseUser] = OrderedDict()
        for dept_id in self._list_department_ids(root_dept_id):
            cursor = 0
            while True:
                payload = self._post_oapi(
                    USER_LISTSIMPLE_URL,
                    {
                        "dept_id": dept_id,
                        "cursor": cursor,
                        "size": 100,
                        "language": "zh_CN",
                    },
                )
                result = payload.get("result")
                if not isinstance(result, dict):
                    result = {}
                for item in result.get("list") or []:
                    if not isinstance(item, dict):
                        continue
                    user_id = _get_first(item, "userid", "userId")
                    if user_id is None or str(user_id) in users:
                        continue
                    users[str(user_id)] = DingTalkEnterpriseUser(
                        user_id=str(user_id),
                        name=_get_first(item, "name"),
                    )
                if not result.get("has_more"):
                    break
                cursor = int(result.get("next_cursor") or 0)
        return list(users.values())

    def _list_department_ids(self, root_dept_id: int) -> list[int]:
        seen: set[int] = set()
        queue: deque[int] = deque([root_dept_id])
        department_ids: list[int] = []
        while queue:
            dept_id = queue.popleft()
            if dept_id in seen:
                continue
            seen.add(dept_id)
            department_ids.append(dept_id)
            payload = self._post_oapi(
                DEPARTMENT_LISTSUB_URL,
                {"dept_id": dept_id, "language": "zh_CN"},
            )
            for child in _extract_department_children(payload.get("result")):
                if child not in seen:
                    queue.append(child)
        return department_ids

    def _post_oapi(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        response = self.http_client.post(
            url,
            params={"access_token": self.enterprise_access_token_getter()},
            json=payload,
        )
        return _raise_for_api_error(response)


def _get_first(payload: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = payload.get(key)
        if value is not None:
            return value
    return None


def _extract_department_children(result: Any) -> list[int]:
    if isinstance(result, dict):
        candidates = result.get("dept_id_list") or result.get("list") or []
    elif isinstance(result, list):
        candidates = result
    else:
        candidates = []

    children: list[int] = []
    for item in candidates:
        value = item.get("dept_id") or item.get("id") if isinstance(item, dict) else item
        try:
            children.append(int(value))
        except (TypeError, ValueError):
            continue
    return children
