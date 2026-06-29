from datetime import datetime

from app.llm.git_summary import MAX_SUMMARY_CHARS, GitLogSummarizer


class RecordingChatClient:
    def __init__(self, response: str) -> None:
        self.response = response
        self.calls = []

    def chat(self, *, messages, format_schema=None):
        self.calls.append({"messages": messages, "format_schema": format_schema})
        return self.response


def test_git_log_summarizer_uses_chat_client_for_log_content():
    chat_client = RecordingChatClient("### 改动简介\n\n- 新增代码节点")
    summarizer = GitLogSummarizer(chat_client)

    summary = summarizer.summarize(
        git_log="abc123\t2026-06-08T10:00:00+08:00\t新增代码节点",
        since=datetime(2026, 6, 3, 0, 0, 0),
        until=datetime(2026, 6, 9, 19, 30, 0),
    )

    assert summary == "### 改动简介\n\n- 新增代码节点"
    assert chat_client.calls[0]["format_schema"] is None
    assert "发布助手" in chat_client.calls[0]["messages"][0]["content"]
    assert "中间件平台发布助手" not in chat_client.calls[0]["messages"][0]["content"]
    assert "abc123" in chat_client.calls[0]["messages"][1]["content"]


def test_git_log_summarizer_strips_thinking_tags_from_llm_output():
    chat_client = RecordingChatClient(
        "<think>internal reasoning</think>\n### 改动简介\n\n- 修复表达式"
    )
    summarizer = GitLogSummarizer(chat_client)

    summary = summarizer.summarize(
        git_log="abc123\t2026-06-08T10:00:00+08:00\t修复表达式",
        since=datetime(2026, 6, 3, 0, 0, 0),
        until=datetime(2026, 6, 9, 19, 30, 0),
    )

    assert "<think>" not in summary
    assert "internal reasoning" not in summary
    assert "修复表达式" in summary


def test_git_log_summarizer_limits_llm_output_length():
    chat_client = RecordingChatClient("### 改动简介\n\n" + ("a" * (MAX_SUMMARY_CHARS + 100)))
    summarizer = GitLogSummarizer(chat_client)

    summary = summarizer.summarize(
        git_log="abc123\t2026-06-08T10:00:00+08:00\t修复表达式",
        since=datetime(2026, 6, 3, 0, 0, 0),
        until=datetime(2026, 6, 9, 19, 30, 0),
    )

    assert len(summary) <= MAX_SUMMARY_CHARS
    assert summary.endswith("...")


def test_git_log_summarizer_returns_local_empty_summary_without_llm_call():
    chat_client = RecordingChatClient("unused")
    summarizer = GitLogSummarizer(chat_client)

    summary = summarizer.summarize(
        git_log="",
        since=datetime(2026, 6, 3, 0, 0, 0),
        until=datetime(2026, 6, 9, 19, 30, 0),
    )

    assert "没有已提交的 git 改动" in summary
    assert chat_client.calls == []
