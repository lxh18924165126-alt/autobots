from app.core.config import Settings
from app.tools.chat_tools import introduce_robot_skills, small_talk_chat


class FakeChatClient:
    def __init__(self) -> None:
        self.calls = []

    def chat(self, *, messages, format_schema=None):
        self.calls.append({"messages": messages, "format_schema": format_schema})
        return "你好，我是钉钉本地 LLM 助手，可以陪你聊一会儿。"


def test_small_talk_chat_uses_unstructured_small_model_reply(tmp_path):
    settings = Settings(_env_file=None, workspace_dir=str(tmp_path), ollama_chat_model="qwen3:1.7b")
    client = FakeChatClient()

    result = small_talk_chat(
        {"message": "你好呀"},
        {"chat_client": client, "user_id": "user-1"},
        settings,
    )

    assert result.ok is True
    assert result.tool_name == "small_talk_chat"
    assert result.message == "你好，我是钉钉本地 LLM 助手，可以陪你聊一会儿。"
    assert client.calls[0]["format_schema"] is None
    system_prompt = client.calls[0]["messages"][0]["content"]
    assert "闲聊" in system_prompt
    assert "不要执行工具" in system_prompt
    assert client.calls[0]["messages"][1]["content"] == "你好呀"


def test_small_talk_chat_includes_partitioned_memory_context(tmp_path):
    settings = Settings(_env_file=None, workspace_dir=str(tmp_path), ollama_chat_model="qwen3:1.7b")
    client = FakeChatClient()

    result = small_talk_chat(
        {"message": "我刚才说了什么？"},
        {
            "chat_client": client,
            "memory_context": {
                "short_term_turns": [
                    {
                        "user_text": "我喜欢 Markdown",
                        "assistant_text": "已记录",
                        "tool_name": "small_talk_chat",
                    }
                ],
                "long_term_memories": ["用户偏好 Markdown"],
            },
        },
        settings,
    )

    assert result.ok is True
    user_prompt = client.calls[0]["messages"][1]["content"]
    assert "我刚才说了什么？" in user_prompt
    assert "我喜欢 Markdown" in user_prompt
    assert "用户偏好 Markdown" in user_prompt


def test_small_talk_chat_returns_safe_fallback_when_model_fails(tmp_path):
    class FailingChatClient:
        def chat(self, *, messages, format_schema=None):
            raise RuntimeError("ollama down")

    settings = Settings(_env_file=None, workspace_dir=str(tmp_path))

    result = small_talk_chat(
        {"message": "在吗"},
        {"chat_client": FailingChatClient()},
        settings,
    )

    assert result.ok is False
    assert result.error_code == "SMALL_TALK_MODEL_ERROR"
    assert "暂时没法闲聊" in result.message


def test_introduce_robot_skills_uses_available_tools_summary(tmp_path):
    settings = Settings(_env_file=None, workspace_dir=str(tmp_path), ollama_chat_model="qwen3:1.7b")
    client = FakeChatClient()
    client_reply = "我可以查询系统状态，也能按权限发送安装包链接。"

    def fake_chat(*, messages, format_schema=None):
        client.calls.append({"messages": messages, "format_schema": format_schema})
        return client_reply

    client.chat = fake_chat

    result = introduce_robot_skills(
        {"message": "你会什么"},
        {
            "chat_client": client,
            "available_tools": [
                {
                    "name": "system_status",
                    "description": "查询当前 Windows 服务器 CPU、内存、磁盘状态",
                    "risk_level": "L0",
                    "response_target": "current_session",
                    "command_template": ["secret"],
                },
                {
                    "name": "small_talk_chat",
                    "description": "闲聊工具",
                    "risk_level": "L0",
                },
            ],
        },
        settings,
    )

    assert result.ok is True
    assert result.tool_name == "introduce_robot_skills"
    assert result.message == client_reply
    assert client.calls[0]["format_schema"] is None
    system_prompt = client.calls[0]["messages"][0]["content"]
    user_prompt = client.calls[0]["messages"][1]["content"]
    assert "工具和技能介绍" in system_prompt
    assert "system_status" in user_prompt
    assert "small_talk_chat" not in user_prompt
    assert "闲聊工具" not in user_prompt
    assert "command_template" not in user_prompt
    assert "secret" not in user_prompt


def test_introduce_robot_skills_returns_fallback_summary_when_model_fails(tmp_path):
    class FailingChatClient:
        def chat(self, *, messages, format_schema=None):
            raise RuntimeError("ollama down")

    settings = Settings(_env_file=None, workspace_dir=str(tmp_path))

    result = introduce_robot_skills(
        {"message": "介绍一下你的技能"},
        {
            "chat_client": FailingChatClient(),
            "available_tools": [
                {"name": "system_status", "description": "查询系统状态", "risk_level": "L0"},
                {"name": "small_talk_chat", "description": "闲聊工具", "risk_level": "L0"},
            ],
        },
        settings,
    )

    assert result.ok is False
    assert result.error_code == "SKILL_INTRO_MODEL_ERROR"
    assert "system_status" in result.message
    assert "small_talk_chat" not in result.message
    assert "闲聊工具" not in result.message
