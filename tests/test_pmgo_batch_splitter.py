from app.pmgo.batch_splitter import PmgoBatchTaskSplitter, split_batch_text_fallback


class FakeChatClient:
    def __init__(self, output: str) -> None:
        self.output = output
        self.calls = []

    def chat(self, *, messages, format_schema=None):
        self.calls.append({"messages": messages, "format_schema": format_schema})
        return self.output


def test_pmgo_batch_splitter_uses_structured_llm_items():
    client = FakeChatClient(
        '{"items":[{"title":"导出报表支持筛选","description":"原文1"},'
        '{"title":"登录失败提示优化","description":"原文2"}]}'
    )

    items = PmgoBatchTaskSplitter(client).split("批量创建任务")

    assert items == [
        {"title": "导出报表支持筛选", "description": "原文1"},
        {"title": "登录失败提示优化", "description": "原文2"},
    ]
    assert client.calls[0]["format_schema"]


def test_pmgo_batch_splitter_falls_back_when_llm_output_is_invalid():
    client = FakeChatClient("不是 JSON")

    items = PmgoBatchTaskSplitter(client).split("1. 导出报表支持筛选\n2. 登录失败提示优化")

    assert items == [
        {"title": "导出报表支持筛选", "description": "导出报表支持筛选"},
        {"title": "登录失败提示优化", "description": "登录失败提示优化"},
    ]


def test_split_batch_text_fallback_ignores_intro_line():
    items = split_batch_text_fallback("批量创建任务：\n- 导出报表支持筛选\n- 登录失败提示优化")

    assert [item["title"] for item in items] == ["导出报表支持筛选", "登录失败提示优化"]
