# 工作待办、联系人与轻量页面

## 模块用途

本项目没有独立前端应用，但包含少量 HTML 页面和只读联系人接口，用于钉钉待办、下载页和外部系统读取人员名单。

## 入口路径

- 工作待办详情：`GET /dingtalk/auth/work-detail/{source_id}`
- 兼容详情：`GET /dingtalk/todo/work-detail/{source_id}`
- 历史个人待办授权：`GET /dingtalk/auth/todo/{target_user_id}`
- 授权交换：`POST /dingtalk/auth/todo/exchange`
- 联系人接口：`GET /contacts/users`
- 下载页：`GET /downloads/{file_id}`

## 适用角色

- 钉钉用户：点击工作待办或下载页。
- 管理员：配置待办权限、联系人接口 token。
- 外部系统调用方：读取组织人员基础名单。

## 主要功能

- 工作待办详情页展示来源编号和说明。
- 历史授权页保留个人待办授权流程。
- 联系人接口返回 `name` 和 `userId`。
- 下载页返回安装包信息和下载按钮。

## 操作步骤

联系人接口调用：

```http
GET /contacts/users
Authorization: Bearer <CONTACTS_API_TOKEN>
```

待办详情由钉钉工作待办点击打开，普通用户不需要手工拼接 URL。

## 字段与参数说明

- `source_id`：待办来源编号。
- `target_user_id`：历史授权目标用户。
- `CONTACTS_API_ENABLED`：联系人接口启用开关。
- `CONTACTS_API_TOKEN`：联系人接口 Bearer token。

## 状态说明

- 联系人接口未启用：404。
- 联系人 token 错误：401。
- 钉钉凭据缺失：503。
- 下载文件缺失或路径非法：404。

## 权限说明

- 联系人接口不复用调试 token，必须单独配置。
- 联系人接口只返回基础字段，不返回手机号、邮箱、unionId 或 token。
- 历史个人授权目标用户需要在配置允许列表中。

## 常见问题

- 联系人接口 404：确认 `CONTACTS_API_ENABLED=true`。
- 联系人接口 401：检查 Bearer token。
- 工作待办详情页内容很少：当前只是详情展示，不处理审批。

## 注意事项

- 当前没有独立前端工程，不需要前端构建命令。
- HTML 页面由 FastAPI 路由直接拼接返回。
- 历史个人待办授权流程与当前工作待办工具能力不同，应按当前 README 和代码理解。

## 暂不支持或待确认能力

- 未发现管理后台。
- 未发现联系人分页或筛选参数。
- 工作待办详情页不包含审批操作。

