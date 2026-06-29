# 联系人、待办与轻量页面

## 功能概述

本项目没有独立前端工程，但包含少量 HTML 页面和联系人接口，服务于钉钉待办、历史授权、下载和外部人员名单读取。

## 关键代码路径

- `app/api/routes_contacts.py`
- `app/api/routes_dingtalk_auth.py`
- `app/api/routes_dingtalk_todo.py`
- `app/api/routes_downloads.py`
- `app/dingtalk/contact.py`
- `app/dingtalk/user_auth.py`
- `app/dingtalk/todo.py`

## 后端 API/页面

- `GET /contacts/users`
- `GET /dingtalk/auth/todo/{target_user_id}`
- `POST /dingtalk/auth/todo/exchange`
- `GET /dingtalk/auth/work-detail/{source_id}`
- `GET /dingtalk/todo/work-detail/{source_id}`
- `GET /downloads/{file_id}`

## 数据模型

- `dingtalk_user_authorizations`
- `dingtalk_auth_states`
- `download_files`

## 权限与安全规则

- 联系人接口必须显式启用，并使用独立 Bearer token。
- 联系人接口只返回 `name` 和 `userId`。
- 历史授权页校验目标用户和 state。
- 待办详情页只展示来源编号，不处理审批操作。

## 测试路径

- `tests/test_contacts_routes.py`
- `tests/test_dingtalk_auth_routes.py`
- `tests/test_dingtalk_user_auth.py`
- `tests/test_dingtalk_work_todo_routes.py`
- `tests/test_download_hosting.py`

## 维护注意事项

- HTML 当前直接在路由中拼接，改动时要保留转义。
- 联系人接口不得扩展返回手机号、邮箱、unionId 或敏感响应。
- 历史个人待办授权与当前工作待办能力要区分。

## 已知限制

- 无独立前端构建。
- 无管理后台。
- 联系人接口未发现分页和筛选参数。

## 待确认问题

- 是否保留历史个人待办授权入口，或后续移除。

