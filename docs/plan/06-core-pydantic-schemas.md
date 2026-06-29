核心 Pydantic Schema 要求：

1. DingTalkIncomingMessage
字段：
- msg_id: str
- conversation_id: str
- conversation_type: Literal["1", "2"]
- conversation_title: Optional[str]
- sender_staff_id: Optional[str]
- sender_nick: Optional[str]
- is_in_at_list: Optional[bool]
- session_webhook: Optional[str]
- session_webhook_expired_time: Optional[int]
- msgtype: str
- text_content: Optional[str]
- raw: dict

2. PlanResponse
字段：
- intent: Literal["chat", "run_tool", "ask_clarification", "require_confirmation", "reject", "no_action"]
- confidence: float，0 到 1
- user_message_summary: str
- tool_name: Optional[str]
- tool_args: dict[str, Any]
- risk_level: Literal["L0", "L1", "L2", "L3", "L4"]
- need_confirmation: bool
- confirmation_text: Optional[str]
- response_target: Literal["current_session", "private", "group", "none"]
- response_format: Literal["text", "markdown"]
- reply_text: Optional[str]
- reasoning_summary: str
注意：reasoning_summary 只能是简短可展示摘要，不能保存或暴露模型完整推理过程。

3. ToolResult
字段：
- ok: bool
- tool_name: str
- message: str
- data: dict[str, Any]
- files: list[GeneratedFile]
- suggested_actions: list[ActionDirective]
- error_code: Optional[str]

4. ActionDirective
字段：
- action: Literal["SESSION_REPLY", "PRIVATE_REPLY", "GROUP_PUSH", "SEND_FILE_TO_USER", "SEND_FILE_TO_GROUP", "NO_ACTION"]
- message_type: Literal["text", "markdown", "file"]
- target_user_id: Optional[str]
- target_conversation_id: Optional[str]
- title: Optional[str]
- content: Optional[str]
- file_path: Optional[str]
- file_name: Optional[str]
- file_type: Optional[str]
- at_user_ids: list[str]
- metadata: dict[str, Any]

5. PolicyDecision
字段：
- allowed: bool
- reason: str
- require_confirmation: bool
- denied_code: Optional[str]
- sanitized_tool_args: dict[str, Any]

6. AgentState
必须定义在 app/agent/state.py。
建议使用 TypedDict 或 Pydantic BaseModel，至少包含：
- message: Optional[DingTalkIncomingMessage]
- user_id: Optional[str]
- conversation_id: Optional[str]
- conversation_type: Optional[str]
- thread_id: str
- text: str
- available_tools: list[dict[str, Any]]
- plan: Optional[PlanResponse]
- policy_decision: Optional[PolicyDecision]
- tool_result: Optional[ToolResult]
- actions: list[ActionDirective]
- final_reply: Optional[str]
- error_code: Optional[str]
- error_message: Optional[str]
- task_no: Optional[str]
- need_confirmation: bool
- audit_events: list[dict[str, Any]]

