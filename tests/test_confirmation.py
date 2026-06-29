from datetime import datetime, timedelta, timezone

from app.agent.confirmation import ConfirmationManager
from app.core.config import Settings
from app.policy.loader import PolicyLoader
from app.storage.db import get_engine, init_database
from app.storage.repositories import TaskRepository


def _manager(tmp_path) -> ConfirmationManager:
    database_url = f"sqlite:///{tmp_path / 'confirm.db'}"
    settings = Settings(_env_file=None, database_url=database_url, workspace_dir=str(tmp_path))
    init_database(settings)
    policy = PolicyLoader.from_files("config/policy.yaml", "config/groups.yaml")
    return ConfirmationManager(settings=settings, policy=policy)


def test_parse_confirmation_command():
    manager = _manager_for_parse_only()

    assert manager.parse_command("确认 task-001").action == "confirm"
    assert manager.parse_command("取消 task-001").action == "cancel"
    assert manager.parse_command("确认").action == "confirm"
    assert manager.parse_command("确认").task_no is None
    assert manager.parse_command("取消").action == "cancel"
    assert manager.parse_command("取消").task_no is None
    assert manager.parse_command("查一下系统状态") is None


def _manager_for_parse_only() -> ConfirmationManager:
    settings = Settings(_env_file=None)
    policy = PolicyLoader.from_files("config/policy.yaml", "config/groups.yaml")
    return ConfirmationManager(settings=settings, policy=policy)


def test_create_pending_task_persists_task(tmp_path):
    manager = _manager(tmp_path)

    task_no = manager.create_pending_task(
        msg_id="msg-1",
        conversation_id="cid-1",
        sender_staff_id="user-1",
        intent="run_tool",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
        now=datetime(2026, 6, 8, 12, 0, tzinfo=timezone.utc),
    )

    engine = get_engine(manager.settings.database_url)
    with TaskRepository.session_scope(engine) as session:
        task = TaskRepository(session).get_by_task_no(task_no)

        assert task.status == "PENDING_CONFIRMATION"
        assert task.need_confirmation is True
        assert task.result_json["expires_at"] == "2026-06-08T12:10:00+00:00"


def test_confirm_pending_task_requires_original_sender_or_admin(tmp_path):
    manager = _manager(tmp_path)
    task_no = manager.create_pending_task(
        msg_id="msg-1",
        conversation_id="cid-1",
        sender_staff_id="example_userid",
        intent="run_tool",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
        now=datetime(2026, 6, 8, 12, 0, tzinfo=timezone.utc),
    )

    denied = manager.handle_text(
        "确认 " + task_no,
        sender_staff_id="unknown_user",
        now=datetime(2026, 6, 8, 12, 1, tzinfo=timezone.utc),
    )
    confirmed = manager.handle_text(
        "确认 " + task_no,
        sender_staff_id="example_userid",
        now=datetime(2026, 6, 8, 12, 2, tzinfo=timezone.utc),
    )

    assert denied.ok is False
    assert denied.code == "CONFIRMATION_FORBIDDEN"
    assert confirmed.ok is True
    assert confirmed.action == "confirm"
    assert confirmed.skip_confirmation_gate is True


def test_admin_can_confirm_other_users_pending_task(tmp_path):
    manager = _manager(tmp_path)
    task_no = manager.create_pending_task(
        msg_id="msg-1",
        conversation_id="cid-1",
        sender_staff_id="other_user",
        intent="run_tool",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
        now=datetime(2026, 6, 8, 12, 0, tzinfo=timezone.utc),
    )

    result = manager.handle_text(
        "确认 " + task_no,
        sender_staff_id="example_userid",
        now=datetime(2026, 6, 8, 12, 1, tzinfo=timezone.utc),
    )

    assert result.ok is True
    assert result.action == "confirm"


def test_confirmation_must_happen_in_original_conversation(tmp_path):
    manager = _manager(tmp_path)
    task_no = manager.create_pending_task(
        msg_id="msg-1",
        conversation_id="cid-1",
        sender_staff_id="example_userid",
        intent="run_tool",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
    )

    result = manager.handle_text(
        "确认 " + task_no,
        sender_staff_id="example_userid",
        conversation_id="cid-2",
    )

    assert result.ok is False
    assert result.code == "CONFIRMATION_CONVERSATION_MISMATCH"
    engine = get_engine(manager.settings.database_url)
    with TaskRepository.session_scope(engine) as session:
        task = TaskRepository(session).get_by_task_no(task_no)
        assert task.status == "PENDING_CONFIRMATION"


def test_cancel_pending_task_updates_status(tmp_path):
    manager = _manager(tmp_path)
    task_no = manager.create_pending_task(
        msg_id="msg-1",
        conversation_id="cid-1",
        sender_staff_id="example_userid",
        intent="run_tool",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
    )

    result = manager.handle_text("取消 " + task_no, sender_staff_id="example_userid")

    assert result.ok is True
    assert result.action == "cancel"
    assert result.message == "已取消任务"


def test_short_confirm_matches_single_pending_task_in_same_conversation(tmp_path):
    manager = _manager(tmp_path)
    task_no = manager.create_pending_task(
        msg_id="msg-1",
        conversation_id="cid-1",
        sender_staff_id="example_userid",
        intent="run_tool",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
        now=datetime(2026, 6, 8, 12, 0, tzinfo=timezone.utc),
    )

    result = manager.handle_text(
        "确认",
        sender_staff_id="example_userid",
        conversation_id="cid-1",
        now=datetime(2026, 6, 8, 12, 1, tzinfo=timezone.utc),
    )

    assert result.ok is True
    assert result.action == "confirm"
    assert result.task_no == task_no
    assert result.skip_confirmation_gate is True


def test_short_cancel_matches_single_pending_task_in_same_conversation(tmp_path):
    manager = _manager(tmp_path)
    task_no = manager.create_pending_task(
        msg_id="msg-1",
        conversation_id="cid-1",
        sender_staff_id="example_userid",
        intent="run_tool",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
    )

    result = manager.handle_text(
        "取消",
        sender_staff_id="example_userid",
        conversation_id="cid-1",
    )

    assert result.ok is True
    assert result.action == "cancel"
    assert result.task_no == task_no
    assert result.message == "已取消任务"


def test_short_confirmation_reports_no_pending_task(tmp_path):
    manager = _manager(tmp_path)

    result = manager.handle_text(
        "确认",
        sender_staff_id="example_userid",
        conversation_id="cid-1",
    )

    assert result.ok is False
    assert result.code == "CONFIRMATION_NOT_FOUND"
    assert result.message == "当前没有待确认任务"


def test_short_confirmation_requires_task_no_when_multiple_pending_tasks(tmp_path):
    manager = _manager(tmp_path)
    first = manager.create_pending_task(
        msg_id="msg-1",
        conversation_id="cid-1",
        sender_staff_id="example_userid",
        intent="run_tool",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
    )
    second = manager.create_pending_task(
        msg_id="msg-2",
        conversation_id="cid-1",
        sender_staff_id="example_userid",
        intent="run_tool",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Dnscache"},
        risk_level="L3",
    )

    result = manager.handle_text(
        "确认",
        sender_staff_id="example_userid",
        conversation_id="cid-1",
    )

    assert result.ok is False
    assert result.code == "CONFIRMATION_AMBIGUOUS"
    assert "存在多个待确认任务" in result.message
    assert first in result.message
    assert second in result.message


def test_short_confirmation_does_not_cross_conversation_or_user(tmp_path):
    manager = _manager(tmp_path)
    task_no = manager.create_pending_task(
        msg_id="msg-1",
        conversation_id="cid-1",
        sender_staff_id="example_userid",
        intent="run_tool",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
    )

    wrong_conversation = manager.handle_text(
        "确认",
        sender_staff_id="example_userid",
        conversation_id="cid-2",
    )
    wrong_user = manager.handle_text(
        "确认",
        sender_staff_id="unknown_user",
        conversation_id="cid-1",
    )

    assert wrong_conversation.ok is False
    assert wrong_user.ok is False
    engine = get_engine(manager.settings.database_url)
    with TaskRepository.session_scope(engine) as session:
        task = TaskRepository(session).get_by_task_no(task_no)
        assert task.status == "PENDING_CONFIRMATION"


def test_expired_pending_task_is_rejected(tmp_path):
    manager = _manager(tmp_path)
    now = datetime(2026, 6, 8, 12, 0, tzinfo=timezone.utc)
    task_no = manager.create_pending_task(
        msg_id="msg-1",
        conversation_id="cid-1",
        sender_staff_id="example_userid",
        intent="run_tool",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
        now=now,
    )

    result = manager.handle_text(
        "确认 " + task_no,
        sender_staff_id="example_userid",
        now=now + timedelta(minutes=11),
    )

    assert result.ok is False
    assert result.code == "CONFIRMATION_EXPIRED"
