from functools import lru_cache

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.constants import AGENT_FRAMEWORK, DEFAULT_PORT, DEFAULT_RECEIVE_MODE


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "dev"
    host: str = "0.0.0.0"
    port: int = DEFAULT_PORT
    database_url: str = "sqlite:///./data/bot.db"

    dingtalk_receive_mode: str = DEFAULT_RECEIVE_MODE
    dingtalk_app_key: str = ""
    dingtalk_app_secret: str = ""
    dingtalk_robot_code: str = ""
    dingtalk_verify_callback_signature: bool = True
    dingtalk_access_token_refresh_skew_seconds: int = 300
    dingtalk_action_dry_run: bool = True
    dingtalk_corp_id: str = ""
    dingtalk_todo_auth_scopes: str = "Todo.Todo.Write,Contact.User.Read"
    dingtalk_open_auth_sdk_url: str = (
        "https://cdn.jsdelivr.net/npm/dingtalk-design-libs@0.2.0/biz/openAuth/+esm"
    )
    approval_todo_target_user_ids: str = "example_approver_userid_a,example_approver_userid_b"
    approval_todo_subject: str = "私聊审批测试"
    approval_todo_due_days: int = 1
    approval_todo_auth_state_ttl_seconds: int = 600
    activation_backend_base_url: str = ""
    activation_backend_hmac_key_id: str = Field(default="", repr=False)
    activation_backend_hmac_secret: str = Field(default="", repr=False)
    activation_callback_hmac_key_id: str = Field(default="", repr=False)
    activation_callback_hmac_secret: str = Field(default="", repr=False)
    activation_result_callback_url: str = ""
    activation_approval_user_ids: str = "example_approver_userid_a,example_approver_userid_b"
    activation_approval_display_names: str = "示例审批人 A,示例审批人 B"
    activation_default_valid_days: int = 365 * 30
    activation_hmac_time_window_seconds: int = 300
    pmgo_backend_base_url: str = ""
    pmgo_backend_hmac_key_id: str = Field(default="", repr=False)
    pmgo_backend_hmac_secret: str = Field(default="", repr=False)
    pmgo_task_admin_user_ids: str = "example_approver_userid_b,example_approver_userid_a"
    pmgo_task_admin_display_names: str = "示例审批人 B,示例审批人 A"
    pmgo_task_unknown_project_id: str = "PROJECT-UNKNOWN"
    pmgo_task_project_confidence_threshold: float = 0.75
    pmgo_task_pending_ttl_seconds: int = 600
    pmgo_task_allow_private: bool = True
    pmgo_batch_task_max_items: int = 30
    pmgo_batch_task_max_text_chars: int = 12000
    pmgo_notify_token: str = Field(default="", repr=False)

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "deepseek-r1:14b"
    ollama_fallback_model: str = "deepseek-r1:32b"
    ollama_timeout_seconds: int = 120
    ollama_temperature: float = 0.1
    ollama_chat_model: str = "qwen3:1.7b"
    ollama_chat_timeout_seconds: int = 60
    ollama_chat_temperature: float = 0.7

    langgraph_checkpoint_mode: str = "memory"
    langgraph_sqlite_checkpoint_path: str = "./data/langgraph_checkpoints.sqlite"
    langgraph_default_thread_prefix: str = "dingtalk"

    memory_enabled: bool = True
    memory_short_term_enabled: bool = True
    memory_long_term_provider: str = "none"
    memory_max_context_turns: int = 5
    memory_top_k: int = 5
    memory_mem0_vector_store_provider: str = "qdrant"
    memory_mem0_vector_store_host: str = "localhost"
    memory_mem0_vector_store_port: int = 6333
    memory_mem0_vector_store_collection: str = "dingtalk_agent_memory"
    memory_mem0_embedding_model_dims: int = 768
    memory_mem0_llm_model: str = "qwen3:1.7b"
    memory_mem0_embedder_model: str = "nomic-embed-text:latest"

    workspace_dir: str = "./workspace"
    public_base_url: str = "http://127.0.0.1:16498"
    max_upload_file_mb: int = 100
    debug_token: str = Field(default="change-me", repr=False)
    log_level: str = "INFO"

    security_require_group_whitelist: bool = True
    security_default_max_tool_timeout_seconds: int = 60
    security_allow_debug_routes: bool = True
    contacts_api_enabled: bool = False
    contacts_api_token: str = Field(default="", repr=False)

    installer_build_scheduler_enabled: bool = True
    installer_build_script_path: str = (
        "E:\\code\\example-middleware-platform\\installer\\build_installer.ps1"
    )
    installer_build_working_dir: str = "E:\\code\\example-middleware-platform\\installer"
    installer_build_weekday: int = 2
    installer_build_hour: int = 18
    installer_build_minute: int = 0
    installer_build_timeout_seconds: int = 3600
    installer_build_powershell_executable: str = "powershell.exe"
    installer_build_git_pull_enabled: bool = True
    installer_build_git_repo_dir: str = "E:\\code\\example-middleware-platform"
    installer_build_git_executable: str = "git.exe"
    installer_build_git_pull_timeout_seconds: int = 300
    installer_build_skip_version_bump: bool = True
    installer_build_git_credentials_ini_path: str = "./config/git_credentials.local.ini"
    installer_build_git_credentials_section: str = "gitee"
    installer_build_status_path: str = "./data/installer-build-status.json"
    installer_build_run_log_dir: str = "./logs/installer-builds"
    installer_build_catch_up_enabled: bool = True
    installer_build_catch_up_window_seconds: int = 172800

    parameterized_platform_build_enabled: bool = True
    parameterized_platform_build_iss_path: str = (
        "E:\\code\\example-parameterized-platform\\SwParaPlatform2\\installer\\TestSetup.iss"
    )
    parameterized_platform_build_working_dir: str = (
        "E:\\code\\example-parameterized-platform\\SwParaPlatform2\\installer"
    )
    parameterized_platform_build_timeout_seconds: int = 3600
    parameterized_platform_build_inno_compiler_executable: str = (
        "C:\\Users\\suma\\AppData\\Local\\Programs\\Inno Setup 6\\ISCC.exe"
    )
    parameterized_platform_build_release_enabled: bool = True
    parameterized_platform_build_require_admin: bool = True
    parameterized_platform_build_project_path: str = (
        "E:\\code\\example-parameterized-platform\\SwParaPlatform2\\SwParaPlatform2.csproj"
    )
    parameterized_platform_build_project_working_dir: str = (
        "E:\\code\\example-parameterized-platform\\SwParaPlatform2"
    )
    parameterized_platform_build_msbuild_executable: str = (
        "C:\\Program Files\\Microsoft Visual Studio\\18\\Community\\MSBuild\\Current\\Bin"
        "\\amd64\\MSBuild.exe"
    )
    parameterized_platform_build_msbuild_configuration: str = "Release"
    parameterized_platform_build_msbuild_platform: str = "AnyCPU"
    parameterized_platform_build_msbuild_target_framework_root_path: str = ""
    parameterized_platform_build_release_timeout_seconds: int = 3600
    parameterized_platform_build_git_pull_enabled: bool = True
    parameterized_platform_build_git_repo_dir: str = "E:\\code\\example-parameterized-platform"
    parameterized_platform_build_git_executable: str = "git.exe"
    parameterized_platform_build_git_pull_timeout_seconds: int = 300
    parameterized_platform_build_git_credentials_ini_path: str = (
        "./config/git_credentials.local.ini"
    )
    parameterized_platform_build_git_credentials_section: str = "gitee"

    @computed_field
    @property
    def agent_framework(self) -> str:
        return AGENT_FRAMEWORK


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
