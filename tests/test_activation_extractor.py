from app.activation.extractor import ActivationApplicationExtractor


class FakeChatClient:
    def __init__(self, responses: list[str]) -> None:
        self.responses = responses
        self.calls: list[dict] = []

    def chat(self, *, messages, format_schema=None) -> str:
        self.calls.append({"messages": messages, "format_schema": format_schema})
        return self.responses.pop(0)


def test_activation_application_extractor_repairs_invalid_first_output():
    chat_client = FakeChatClient(
        [
            "不是 JSON",
            '{"applicant":"申请人","project_name":"项目A","reason":"客户试用","quantity":2,"applied_at":null}',
        ]
    )
    extractor = ActivationApplicationExtractor(chat_client)

    result = extractor.extract(
        text="@机器人 申请项目A激活码2个，客户试用",
        applicant="申请人",
        allowed_projects=["项目A", "项目B"],
    )

    assert result.project_name == "项目A"
    assert result.reason == "客户试用"
    assert result.quantity == 2
    assert len(chat_client.calls) == 2
