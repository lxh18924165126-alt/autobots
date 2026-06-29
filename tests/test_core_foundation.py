from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import BotError
from app.core.redaction import redact_mapping, redact_secret_value
from app.main import app


def test_settings_defaults_match_foundation_requirements():
    settings = Settings(_env_file=None)

    assert settings.app_env == "dev"
    assert settings.host == "0.0.0.0"
    assert settings.port == 16498
    assert settings.database_url == "sqlite:///./data/bot.db"
    assert settings.dingtalk_receive_mode == "http"
    assert settings.ollama_model == "deepseek-r1:14b"
    assert settings.langgraph_checkpoint_mode == "memory"
    assert settings.agent_framework == "langgraph"
    assert settings.installer_build_scheduler_enabled is True
    assert (
        settings.installer_build_script_path
        == "E:\\code\\yuxi-middleware-platform\\installer\\build_installer.ps1"
    )
    assert settings.installer_build_working_dir == "E:\\code\\yuxi-middleware-platform\\installer"
    assert settings.installer_build_weekday == 2
    assert settings.installer_build_hour == 18
    assert settings.installer_build_minute == 0
    assert settings.installer_build_git_pull_enabled is True
    assert settings.installer_build_git_repo_dir == "E:\\code\\yuxi-middleware-platform"
    assert settings.installer_build_skip_version_bump is True
    assert settings.installer_build_git_credentials_ini_path == (
        "./config/git_credentials.local.ini"
    )
    assert settings.installer_build_git_credentials_section == "gitee"
    assert settings.installer_build_status_path == "./data/installer-build-status.json"
    assert settings.installer_build_run_log_dir == "./logs/installer-builds"
    assert settings.installer_build_catch_up_enabled is True
    assert settings.installer_build_catch_up_window_seconds == 172800
    assert settings.parameterized_platform_build_enabled is True
    assert (
        settings.parameterized_platform_build_iss_path
        == "E:\\code\\yuxi-parameterized-platform\\SwParaPlatform2\\installer\\TestSetup.iss"
    )
    assert (
        settings.parameterized_platform_build_git_repo_dir
        == "E:\\code\\yuxi-parameterized-platform"
    )
    assert settings.parameterized_platform_build_release_enabled is True
    assert settings.parameterized_platform_build_require_admin is True
    assert (
        settings.parameterized_platform_build_project_path
        == "E:\\code\\yuxi-parameterized-platform\\SwParaPlatform2\\SwParaPlatform2.csproj"
    )
    assert settings.parameterized_platform_build_msbuild_configuration == "Release"
    assert settings.parameterized_platform_build_msbuild_platform == "AnyCPU"
    assert settings.parameterized_platform_build_git_credentials_ini_path == (
        "./config/git_credentials.local.ini"
    )
    assert settings.parameterized_platform_build_git_credentials_section == "gitee"


def test_redaction_masks_sensitive_values_recursively():
    payload = {
        "accessToken": "abc123456789",
        "nested": {"appSecret": "secret-value"},
        "normal": "visible",
    }

    redacted = redact_mapping(payload)

    assert redacted["accessToken"] == "ab********89"
    assert redacted["nested"]["appSecret"] == "se********ue"
    assert redacted["normal"] == "visible"
    assert redact_secret_value("short") == "*****"


def test_bot_error_exposes_safe_payload():
    error = BotError(code="CONFIG_MISSING", message="配置缺失", details={"field": "app_key"})

    assert error.to_dict() == {
        "code": "CONFIG_MISSING",
        "message": "配置缺失",
        "details": {"field": "app_key"},
    }


def test_health_endpoint_reports_langgraph_framework():
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response.json()["agent_framework"] == "langgraph"
