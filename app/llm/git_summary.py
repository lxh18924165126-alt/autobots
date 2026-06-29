from datetime import datetime

from app.llm.client import LLMChatClient
from app.llm.json_utils import strip_thinking_tags

MAX_SUMMARY_CHARS = 4000


class GitLogSummarizer:
    def __init__(self, chat_client: LLMChatClient) -> None:
        self.chat_client = chat_client

    def summarize(self, *, git_log: str, since: datetime, until: datetime) -> str:
        if not git_log.strip():
            return (
                "### 改动简介\n\n"
                f"- {self._format_time(since)} 到 {self._format_time(until)} "
                "期间没有已提交的 git 改动。"
            )

        output = self.chat_client.chat(
            messages=self._messages(git_log=git_log, since=since, until=until),
            format_schema=None,
        )
        output = self.clean_summary_output(output)
        if not output:
            return self.fallback_summary(git_log=git_log, since=since, until=until)
        return output

    def _messages(
        self,
        *,
        git_log: str,
        since: datetime,
        until: datetime,
    ) -> list[dict[str, str]]:
        return [
            {
                "role": "system",
                "content": (
                    "你是安装包发布助手。请只基于用户提供的 git 日志，"
                    "整理一篇面向内部业务和实施人员的简明改动简介。"
                    "不要编造日志中没有的信息，不要输出模型推理过程。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"时间范围：{self._format_time(since)} 到 {self._format_time(until)}\n\n"
                    "git 日志格式为：提交短哈希、提交时间、提交标题。\n\n"
                    f"{git_log}\n\n"
                    "请输出 Markdown，标题使用“### 改动简介”，下面用 3-8 条要点概括。"
                ),
            },
        ]

    @staticmethod
    def fallback_summary(*, git_log: str, since: datetime, until: datetime) -> str:
        lines = [line.strip() for line in git_log.splitlines() if line.strip()]
        bullets = []
        for line in lines[:8]:
            parts = line.split("\t")
            subject = parts[-1] if parts else line
            bullets.append(f"- {subject}")
        if not bullets:
            bullets.append("- 未能解析到有效提交。")
        period = f"{GitLogSummarizer._format_time(since)} 到 {GitLogSummarizer._format_time(until)}"
        return "### 改动简介\n\n" + f"时间范围：{period}\n\n" + "\n".join(bullets)

    @staticmethod
    def _format_time(value: datetime) -> str:
        return value.strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def clean_summary_output(text: str) -> str:
        cleaned = strip_thinking_tags(text).strip()
        if len(cleaned) <= MAX_SUMMARY_CHARS:
            return cleaned
        return cleaned[: MAX_SUMMARY_CHARS - 3].rstrip() + "..."


def build_git_log_summarizer(chat_client: LLMChatClient) -> GitLogSummarizer:
    return GitLogSummarizer(chat_client)
