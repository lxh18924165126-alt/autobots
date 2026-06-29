配置文件要求：

.env.example 必须包含：
APP_ENV=dev
HOST=0.0.0.0
PORT=16498
DATABASE_URL=sqlite:///./data/bot.db

DINGTALK_RECEIVE_MODE=http
DINGTALK_APP_KEY=
DINGTALK_APP_SECRET=
DINGTALK_ROBOT_CODE=
DINGTALK_VERIFY_CALLBACK_SIGNATURE=true
DINGTALK_ACTION_DRY_RUN=true
DINGTALK_ACCESS_TOKEN_REFRESH_SKEW_SECONDS=300

OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=deepseek-r1:14b
OLLAMA_FALLBACK_MODEL=deepseek-r1:32b
OLLAMA_CHAT_MODEL=qwen3:1.7b
OLLAMA_TIMEOUT_SECONDS=120
OLLAMA_TEMPERATURE=0.1

LANGGRAPH_CHECKPOINT_MODE=memory
LANGGRAPH_SQLITE_CHECKPOINT_PATH=./data/langgraph_checkpoints.sqlite
LANGGRAPH_DEFAULT_THREAD_PREFIX=dingtalk

WORKSPACE_DIR=./workspace
PUBLIC_BASE_URL=http://127.0.0.1:16498
MAX_UPLOAD_FILE_MB=100
DEBUG_TOKEN=change-me
LOG_LEVEL=INFO

SECURITY_REQUIRE_GROUP_WHITELIST=true
SECURITY_DEFAULT_MAX_TOOL_TIMEOUT_SECONDS=60
SECURITY_ALLOW_DEBUG_ROUTES=true

CONTACTS_API_ENABLED=false
CONTACTS_API_TOKEN=

INSTALLER_BUILD_SCHEDULER_ENABLED=true
INSTALLER_BUILD_SCRIPT_PATH=E:\code\example-middleware-platform\installer\build_installer.ps1
INSTALLER_BUILD_WORKING_DIR=E:\code\example-middleware-platform\installer
INSTALLER_BUILD_SKIP_VERSION_BUMP=true
INSTALLER_BUILD_WEEKDAY=2
INSTALLER_BUILD_HOUR=18
INSTALLER_BUILD_MINUTE=0
INSTALLER_BUILD_TIMEOUT_SECONDS=3600
INSTALLER_BUILD_POWERSHELL_EXECUTABLE=powershell.exe
INSTALLER_BUILD_GIT_PULL_ENABLED=true
INSTALLER_BUILD_GIT_REPO_DIR=E:\code\example-middleware-platform
INSTALLER_BUILD_GIT_EXECUTABLE=git.exe
INSTALLER_BUILD_GIT_PULL_TIMEOUT_SECONDS=300
INSTALLER_BUILD_GIT_CREDENTIALS_INI_PATH=./config/git_credentials.local.ini
INSTALLER_BUILD_GIT_CREDENTIALS_SECTION=gitee

PARAMETERIZED_PLATFORM_BUILD_ENABLED=true
PARAMETERIZED_PLATFORM_BUILD_ISS_PATH=E:\code\example-parameterized-platform\SwParaPlatform2\installer\TestSetup.iss
PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR=E:\code\example-parameterized-platform\SwParaPlatform2\installer
PARAMETERIZED_PLATFORM_BUILD_TIMEOUT_SECONDS=3600
PARAMETERIZED_PLATFORM_BUILD_INNO_COMPILER_EXECUTABLE=C:\Users\suma\AppData\Local\Programs\Inno Setup 6\ISCC.exe
PARAMETERIZED_PLATFORM_BUILD_RELEASE_ENABLED=true
PARAMETERIZED_PLATFORM_BUILD_REQUIRE_ADMIN=true
PARAMETERIZED_PLATFORM_BUILD_PROJECT_PATH=E:\code\example-parameterized-platform\SwParaPlatform2\SwParaPlatform2.csproj
PARAMETERIZED_PLATFORM_BUILD_PROJECT_WORKING_DIR=E:\code\example-parameterized-platform\SwParaPlatform2
PARAMETERIZED_PLATFORM_BUILD_MSBUILD_EXECUTABLE=C:\Program Files\Microsoft Visual Studio\18\Community\MSBuild\Current\Bin\amd64\MSBuild.exe
PARAMETERIZED_PLATFORM_BUILD_MSBUILD_CONFIGURATION=Release
PARAMETERIZED_PLATFORM_BUILD_MSBUILD_PLATFORM=AnyCPU
PARAMETERIZED_PLATFORM_BUILD_MSBUILD_TARGET_FRAMEWORK_ROOT_PATH=
PARAMETERIZED_PLATFORM_BUILD_RELEASE_TIMEOUT_SECONDS=3600
PARAMETERIZED_PLATFORM_BUILD_GIT_PULL_ENABLED=true
PARAMETERIZED_PLATFORM_BUILD_GIT_REPO_DIR=E:\code\example-parameterized-platform
PARAMETERIZED_PLATFORM_BUILD_GIT_EXECUTABLE=git.exe
PARAMETERIZED_PLATFORM_BUILD_GIT_PULL_TIMEOUT_SECONDS=300
PARAMETERIZED_PLATFORM_BUILD_GIT_CREDENTIALS_INI_PATH=./config/git_credentials.local.ini
PARAMETERIZED_PLATFORM_BUILD_GIT_CREDENTIALS_SECTION=gitee

最小机器人 demo 可以在运行环境中将 `SECURITY_REQUIRE_GROUP_WHITELIST=false` 用于免群白名单接入新群，但仍必须通过 `PolicyGuard`。如果需要所有用户都能使用 demo、闲聊和技能介绍工具，可以在 `config/policy.yaml` 中配置 `users."*"` 默认用户策略，并只开放 `small_talk_chat`、`introduce_robot_skills`、`test_private_reply`、`test_group_reply` 等低风险工具。

`OLLAMA_CHAT_MODEL` 用于 `small_talk_chat` 闲聊工具和 `introduce_robot_skills` 技能介绍工具。该模型只生成自然语言回复，不负责 Plan 结构化输出，也不能执行工具；Planner 判断用户不是调用现有业务工具时，应让流程选择 `small_talk_chat`；当用户询问机器人会什么、有哪些工具/技能、能做什么时，应选择 `introduce_robot_skills`。`introduce_robot_skills` 生成介绍时只能基于当前 Planner 可见的 `available_tools` 摘要，并必须先过滤掉 `small_talk_chat`，避免向用户暴露或介绍闲聊工具。两者都按普通工具链经过 `ToolRegistry`、`PolicyGuard`、工具执行、动作发送和审计。

`PUBLIC_BASE_URL` 用于生成本服务对外可访问的下载链接，例如
`http://127.0.0.1:16498/downloads/{file_id}`；生产或内网部署时应配置为钉钉用户可以访问的域名或代理地址。

`MAX_UPLOAD_FILE_MB` 仅约束仍走钉钉 `sampleFile` 的通用文件发送工具；
中间件平台和参数化平台安装包不再经过钉钉媒体上传，也不再受 zip 中转或分卷发送策略约束。

`CONTACTS_API_ENABLED` 控制外部人员名单接口 `GET /contacts/users`，默认必须为 `false`。
只有明确需要给外部系统读取钉钉组织人员基础名单时才设为 `true`。
`CONTACTS_API_TOKEN` 是该接口独立使用的 Bearer token，调用方必须传
`Authorization: Bearer <CONTACTS_API_TOKEN>`；不要复用 `DEBUG_TOKEN`，也不要把 token
写入日志、响应或文档示例中的真实值。接口响应只允许包含 `total` 和 `users`，其中每个用户
只包含 `name` 与 `userId`。钉钉开发者后台必须已为企业内部应用开通通讯录部门列表和部门用户
基础信息相关权限，并配置足够的通讯录可见范围。

`INSTALLER_BUILD_*` 与 `PARAMETERIZED_PLATFORM_BUILD_*` 配置用于服务内后台定时打包任务。
默认随 FastAPI 服务启动，按本机时间每周三 `18:00` 执行两个打包任务：
`example-middleware-platform` 先 `git pull --ff-only`，再执行
`E:\code\example-middleware-platform\installer\build_installer.ps1`。默认
`INSTALLER_BUILD_SKIP_VERSION_BUMP=true`，调用该 PowerShell 脚本时追加 `-SkipVersionBump`，
使中间件平台自动打包不自动递增安装器 `AppVersion`；如需沿用安装器脚本的自动版本递增行为，
可将该配置改为 `false`；
`example-parameterized-platform` 先 `git pull --ff-only`，再检查当前服务进程是否具备管理员权限，
然后使用 MSBuild 以 `Release|AnyCPU` 编译
`E:\code\example-parameterized-platform\SwParaPlatform2\SwParaPlatform2.csproj`，最后调用 Inno Setup
编译器处理 `E:\code\example-parameterized-platform\SwParaPlatform2\installer\TestSetup.iss`。
`INSTALLER_BUILD_WEEKDAY` 使用 Python 约定，周一为 `0`，周三为 `2`，周日为 `6`，
两个任务共用该调度时间。git 拉取失败、管理员权限缺失或 Release 编译失败时不继续执行
对应任务的后续打包步骤。该任务是固定运维任务，不依赖 Codex App 自动化，也不经过 LLM
工具调用链。

服务内定时打包的 `git pull --ff-only` 可以读取本地未跟踪 ini 凭据文件，默认路径为
`config/git_credentials.local.ini`，默认 section 为 `gitee`。文件格式如下，真实值只保存在
部署机器本地，不写入源码、文档、日志或提交记录：

```ini
[gitee]
username = your-gitee-username
password = your-gitee-password-or-token
```

读取到凭据后，打包 runner 通过临时 `GIT_ASKPASS` 脚本和子进程环境变量向 `git.exe` 提供
用户名和密码，并在该次 `git pull` 中禁用 Git Credential Manager 交互，避免 Windows Service
账户缺少交互式凭据时卡住或失败。凭据不会拼接进命令行。

参数化平台项目的 Release 构建会触发 COM 注册并写入 `HKEY_CLASSES_ROOT`。本服务不应整体
改成“默认管理员运行”；只有启用参数化平台 Release 编译的部署实例需要以管理员权限启动，
或改由 Windows 计划任务“使用最高权限运行”来承载该编译打包步骤。
当前服务器已安装 .NET Framework 4.8 Developer Pack。其他部署环境未安装时，可通过
`PARAMETERIZED_PLATFORM_BUILD_MSBUILD_TARGET_FRAMEWORK_ROOT_PATH` 临时指定已有 v4.8
引用程序集根目录；长期部署建议安装 .NET Framework 4.8 Developer Pack。

`send_middleware_installer_package` 工具复用 `INSTALLER_BUILD_WORKING_DIR` 和
`INSTALLER_BUILD_GIT_REPO_DIR`：工具从 `INSTALLER_BUILD_WORKING_DIR/Output` 中选择最新的
`*.exe`、`*.msi` 或 `*.zip` 安装包，并以最新安装包打包时间为锚点，在
`INSTALLER_BUILD_GIT_REPO_DIR` 中读取打包时间往前 7 天到打包时间之间的 `git log`，用于生成随包发送的 Markdown 改动简介。`git log` 读取失败或超时时，
Markdown 中应使用可读 fallback 说明 git 日志暂不可用，但不能阻断安装包注册和下载链接发送。工具会把最新安装包
注册为本服务托管下载文件，使用 `PUBLIC_BASE_URL` 生成稳定下载页 URL；同一安装包版本重复注册时沿用
同一个 URL，不复制到 `WORKSPACE_DIR`，不压缩为 zip，不拆分分卷，也不生成 `SEND_FILE_TO_GROUP`
动作。下载页必须显示安装包名称、打包时间、下载次数和下载按钮。

当 `INSTALLER_BUILD_GIT_EXECUTABLE` 保持默认 `git.exe` 时，工具会优先使用当前进程 `PATH`，
找不到时自动尝试 `C:\Program Files\Git\cmd\git.exe` 等常见 Windows Git 安装路径。执行
`git log` 时会追加 `-c safe.directory=<INSTALLER_BUILD_GIT_REPO_DIR>`，避免 Windows 服务账户
与交互用户不同导致 Git 拒绝读取仓库。

`send_parameterized_platform_installer_package` 工具复用 `PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR`
和 `PARAMETERIZED_PLATFORM_BUILD_GIT_REPO_DIR`：工具从
`E:\code\example-parameterized-platform\SwParaPlatform2\installer\Output`
（即 `PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR/Output`）中选择最新的 `*.exe`、`*.msi` 或
`*.zip` 安装包，并在 `E:\code\example-parameterized-platform`
（即 `PARAMETERIZED_PLATFORM_BUILD_GIT_REPO_DIR`）读取从最新安装包打包时间往前 7 天到打包时间之间的
`git log`，用于生成随包发送的 Markdown 改动简介。`git log` 读取失败或超时时，
Markdown 中应使用可读 fallback 说明 git 日志暂不可用，但不能阻断安装包注册和下载链接发送。工具同样复用本服务
`/downloads/{file_id}` 下载页，只发送改动简介和下载链接，不走钉钉媒体上传、zip 中转、分卷或
`SEND_FILE_TO_GROUP`。

`PARAMETERIZED_PLATFORM_BUILD_GIT_EXECUTABLE` 同样支持默认 `git.exe` 自动解析到常见 Windows Git
绝对路径，并在执行 `git log` 时使用 `-c safe.directory=<PARAMETERIZED_PLATFORM_BUILD_GIT_REPO_DIR>`。

下载托管服务的安装包白名单根目录只能包含
`INSTALLER_BUILD_WORKING_DIR/Output` 和 `PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR/Output`。
注册、展示和实际下载文件时都必须校验源文件仍位于这两个 `Output` 目录之一，不得放宽到项目根目录、
`WORKSPACE_DIR` 或用户输入路径。

config/groups.yaml 示例：
groups:
  "example_conversation_id":
    name: "测试群"
    enabled: true
    open_conversation_id: ""
    require_at: true
    allowed_tools:
      - system_status
      - small_talk_chat
      - introduce_robot_skills
      - windows_service_status
      - generate_text_report
      - send_middleware_installer_package
      - send_parameterized_platform_installer_package

主动群发和群文件发送必须使用 `open_conversation_id` 映射。即使某个工具配置了
`allow_any_group: true`，未知群也不会把普通 `conversationId` 当作 `openConversationId`；
缺少映射时应返回“缺少 openConversationId”之类的明确错误。`send_middleware_installer_package`
和 `send_parameterized_platform_installer_package` 只发送 Markdown 改动简介和下载链接，不走群文件发送；
如果当前群没有 `open_conversation_id`，可以降级为当前 `sessionWebhook` 的 `SESSION_REPLY`。

config/policy.yaml 示例：
users:
  "example_userid":
    name: "管理员"
    roles: ["admin", "ops"]
    allowed_tools: ["*"]
  "*":
    name: "默认用户"
    roles: ["user"]
    allowed_tools:
      - small_talk_chat
      - introduce_robot_skills
      - send_middleware_installer_package
      - send_parameterized_platform_installer_package
groups:
  "example_conversation_id":
    allowed_tools:
      - system_status
      - small_talk_chat
      - introduce_robot_skills
      - windows_service_status
      - generate_text_report
      - send_middleware_installer_package
      - send_parameterized_platform_installer_package
risk:
  L0:
    require_confirmation: false
  L1:
    require_confirmation: false
  L2:
    require_confirmation: true
  L3:
    require_confirmation: true
  L4:
    deny: true

config/tools.yaml 示例：
tools:
  - name: system_status
    description: "查询当前 Windows 服务器 CPU、内存、磁盘状态"
    type: python_function
    risk_level: L0
    enabled: true
    timeout_seconds: 10
    response_target: current_session
    response_format: markdown
  - name: small_talk_chat
    description: "闲聊回复工具；当用户只是问候、闲聊、感谢或未要求调用业务工具时调用，使用本地 Ollama 小模型生成自然语言回复"
    type: python_function
    risk_level: L0
    enabled: true
    timeout_seconds: 30
    response_target: current_session
    response_format: text
    args_schema:
      message:
        type: string
        required: true
  - name: introduce_robot_skills
    description: "技能介绍工具；当用户询问机器人会什么、有哪些工具/技能、能做什么时调用，基于当前 Planner 可见工具摘要生成简短中文介绍，但介绍前过滤 small_talk_chat"
    type: python_function
    risk_level: L0
    enabled: true
    timeout_seconds: 30
    response_target: current_session
    response_format: text
    args_schema:
      message:
        type: string
        required: false
  - name: windows_service_status
    description: "查询指定 Windows 服务状态"
    type: windows_command
    risk_level: L0
    enabled: true
    timeout_seconds: 10
    command_template:
      - "sc.exe"
      - "query"
      - "{{service_name}}"
    args_schema:
      service_name:
        type: string
        pattern: "^[A-Za-z0-9_.-]{1,80}$"
        required: true
  - name: restart_windows_service
    description: "重启指定 Windows 服务，默认高风险，需要确认"
    type: windows_command
    risk_level: L3
    enabled: false
    requires_confirmation: true
    timeout_seconds: 60
    command_template:
      - "powershell.exe"
      - "-NoProfile"
      - "-ExecutionPolicy"
      - "Bypass"
      - "-Command"
      - "Restart-Service -Name '{{service_name}}' -Force"
    args_schema:
      service_name:
        type: string
        pattern: "^[A-Za-z0-9_.-]{1,80}$"
        required: true
  - name: generate_text_report
    description: "生成一个测试报告文件"
    type: python_function
    risk_level: L1
    enabled: true
    timeout_seconds: 20

  - name: send_middleware_installer_package
    description: "发送中间件平台安装包"
    type: python_function
    risk_level: L1
    enabled: true
    timeout_seconds: 120
    response_target: group
    response_format: markdown
    allow_any_group: true
  - name: send_parameterized_platform_installer_package
    description: "发送参数化平台安装包下载链接；按最新安装包打包时间往前 7 天整理参数化平台 git 改动简介，并发送本服务下载页链接"
    type: python_function
    risk_level: L1
    enabled: true
    timeout_seconds: 120
    response_target: group
    response_format: markdown
    allow_any_group: true

  # 最小钉钉机器人交互 demo 工具；仅使用示例用户/会话，不写真实 ID。
  - name: test_private_reply
    description: "演示工具执行后私聊回复"
    type: python_function
    risk_level: L0
    enabled: true
    timeout_seconds: 10
    response_target: private
    response_format: text
  - name: test_group_reply
    description: "演示工具执行后回到当前群会话"
    type: python_function
    risk_level: L0
    enabled: true
    timeout_seconds: 10
    response_target: group
    response_format: text
  - name: send_demo_group_file
    description: "演示工具执行后向当前群聊发送默认测试文件"
    type: python_function
    risk_level: L0
    enabled: true
    timeout_seconds: 10
    response_target: group
    response_format: text
