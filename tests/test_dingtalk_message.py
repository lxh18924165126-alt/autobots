from app.dingtalk.models import DingTalkIncomingMessage


def test_incoming_text_message_parses_dingtalk_aliases():
    message = DingTalkIncomingMessage.model_validate(
        {
            "msgId": "msg-1",
            "conversationId": "cid-1",
            "conversationType": "2",
            "conversationTitle": "测试群",
            "senderStaffId": "user-1",
            "senderNick": "张三",
            "isInAtList": True,
            "sessionWebhook": "https://example.invalid/session",
            "sessionWebhookExpiredTime": 1710000000000,
            "msgtype": "text",
            "text": {"content": "@机器人 查一下系统状态"},
        }
    )

    assert message.msg_id == "msg-1"
    assert message.conversation_id == "cid-1"
    assert message.is_group_chat
    assert message.is_text
    assert message.text_content == "@机器人 查一下系统状态"
    assert message.should_enter_workflow


def test_group_message_without_at_does_not_enter_workflow():
    message = DingTalkIncomingMessage.model_validate(
        {
            "msgId": "msg-2",
            "conversationId": "cid-1",
            "conversationType": "2",
            "senderStaffId": "user-1",
            "isInAtList": False,
            "msgtype": "text",
            "text": {"content": "查一下系统状态"},
        }
    )

    assert not message.should_enter_workflow


def test_private_text_message_enters_workflow_without_at():
    message = DingTalkIncomingMessage.model_validate(
        {
            "msgId": "msg-3",
            "conversationId": "cid-private",
            "conversationType": "1",
            "senderStaffId": "user-1",
            "isInAtList": False,
            "msgtype": "text",
            "text": {"content": "查一下系统状态"},
        }
    )

    assert message.should_enter_workflow


def test_rich_text_message_extracts_text_and_picture_attachment():
    message = DingTalkIncomingMessage.model_validate(
        {
            "msgId": "msg-rich-1",
            "conversationId": "cid-1",
            "conversationType": "2",
            "senderStaffId": "user-1",
            "isInAtList": True,
            "msgtype": "richText",
            "content": {
                "richText": [
                    {"type": "text", "text": "@机器人 请创建需求：截图里的按钮错位"},
                    {"type": "picture", "downloadCode": "download-code-1"},
                    {"type": "picture", "pictureDownloadCode": "download-code-2"},
                ]
            },
        }
    )

    assert message.is_text
    assert message.text_content == "@机器人 请创建需求：截图里的按钮错位"
    assert message.normalized_text == "@机器人 请创建需求：截图里的按钮错位"
    assert message.should_enter_workflow
    assert [item.source_attachment_id for item in message.message_attachments] == [
        "msg-rich-1:1",
        "msg-rich-1:2",
    ]
    assert [item.download_code for item in message.message_attachments] == [
        "download-code-1",
        "download-code-2",
    ]


def test_rich_text_message_extracts_text_when_dingtalk_omits_text_type():
    message = DingTalkIncomingMessage.model_validate(
        {
            "msgId": "msg-rich-real",
            "conversationId": "cid-1",
            "conversationType": "2",
            "senderStaffId": "user-1",
            "isInAtList": True,
            "msgtype": "richText",
            "content": {
                "richText": [
                    {"text": "@示例开发部助理"},
                    {
                        "text": (
                            "考特斯新增需求两点：1、无纸化增加两个字段“机械号”“设计变更”"
                            "通过字段搜索"
                        )
                    },
                    {"text": "\n"},
                    {"type": "picture", "downloadCode": "download-code-1"},
                ]
            },
        }
    )

    assert message.text_content == (
        "@示例开发部助理考特斯新增需求两点：1、无纸化增加两个字段“机械号”“设计变更”"
        "通过字段搜索"
    )
    assert message.should_enter_workflow


def test_rich_text_picture_without_text_does_not_enter_workflow():
    message = DingTalkIncomingMessage.model_validate(
        {
            "msgId": "msg-rich-2",
            "conversationId": "cid-1",
            "conversationType": "2",
            "senderStaffId": "user-1",
            "isInAtList": True,
            "msgtype": "richText",
            "content": {"richText": [{"type": "picture", "downloadCode": "download-code-1"}]},
        }
    )

    assert message.text_content == ""
    assert not message.should_enter_workflow
