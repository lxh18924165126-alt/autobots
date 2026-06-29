import re
from dataclasses import dataclass, field
from typing import Any

from app.core.config import Settings
from app.dingtalk.models import DingTalkIncomingMessage
from app.llm.schemas import PlanResponse
from app.policy.models import PolicyDecision
from app.storage.db import get_engine, init_database
from app.storage.repositories import MemoryTurnRepository
from app.tools.schemas import ToolResult

MEMORY_AGENT_ID = "dingtalk-local-llm-agent-bot"
SENSITIVE_TOOL_NAMES = {
    "apply_activation_code",
    "create_private_approval_todo",
}
SENSITIVE_TEXT_PATTERN = re.compile(
    r"(access\s*token|session\s*webhook|app\s*secret|secret|token\s*=|"
    r"password|passwd|密钥|密码|激活码|授权码|注册码)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class MemoryScope:
    user_id: str
    agent_id: str
    run_id: str
    conversation_id: str
    sender_staff_id: str | None


@dataclass
class MemoryContext:
    scope: MemoryScope
    short_term_turns: list[dict[str, str | None]] = field(default_factory=list)
    long_term_memories: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_prompt_dict(self) -> dict[str, Any]:
        return {
            "scope": {
                "user_id": self.scope.user_id,
                "agent_id": self.scope.agent_id,
                "run_id": self.scope.run_id,
            },
            "short_term_turns": self.short_term_turns,
            "long_term_memories": self.long_term_memories,
        }


@dataclass
class MemoryWriteDecision:
    short_term_written: bool = False
    long_term_written: bool = False
    skipped_reason: str | None = None


class Mem0LongTermMemoryProvider:
    def __init__(self, *, client: Any | None = None, settings: Settings | None = None) -> None:
        self.settings = settings
        self.client = client if client is not None else self._build_client(settings)

    def search(self, *, query: str, scope: MemoryScope, top_k: int) -> list[str]:
        result = self.client.search(
            query=query,
            filters=self._scope_filters(scope),
            top_k=top_k,
        )
        return self._extract_memories(result)

    def add(
        self,
        *,
        messages: list[dict[str, str]],
        scope: MemoryScope,
        metadata: dict[str, Any],
    ) -> Any:
        return self.client.add(
            messages=messages,
            user_id=scope.user_id,
            agent_id=scope.agent_id,
            run_id=scope.run_id,
            metadata=metadata,
        )

    def delete_scope(self, *, scope: MemoryScope) -> Any:
        return self.client.delete_all(
            user_id=scope.user_id,
            agent_id=scope.agent_id,
            run_id=scope.run_id,
        )

    @staticmethod
    def _scope_filters(scope: MemoryScope) -> dict[str, Any]:
        return {
            "AND": [
                {"user_id": scope.user_id},
                {"agent_id": scope.agent_id},
            ]
        }

    @staticmethod
    def _extract_memories(result: Any) -> list[str]:
        raw_results = result.get("results", []) if isinstance(result, dict) else result
        memories: list[str] = []
        if not isinstance(raw_results, list):
            return memories
        for item in raw_results:
            if isinstance(item, str):
                memories.append(item)
            elif isinstance(item, dict):
                value = item.get("memory") or item.get("text") or item.get("content")
                if value:
                    memories.append(str(value))
        return memories

    @staticmethod
    def _build_client(settings: Settings | None) -> Any:
        try:
            from mem0 import Memory
        except Exception as exc:  # pragma: no cover - depends on optional package
            raise RuntimeError("mem0ai is not installed") from exc
        if settings is None:
            return Memory()
        config = {
            "vector_store": {
                "provider": settings.memory_mem0_vector_store_provider,
                "config": {
                    "collection_name": settings.memory_mem0_vector_store_collection,
                    "host": settings.memory_mem0_vector_store_host,
                    "port": settings.memory_mem0_vector_store_port,
                    "embedding_model_dims": settings.memory_mem0_embedding_model_dims,
                },
            },
            "llm": {
                "provider": "ollama",
                "config": {
                    "model": settings.memory_mem0_llm_model,
                    "temperature": 0,
                    "ollama_base_url": settings.ollama_base_url,
                },
            },
            "embedder": {
                "provider": "ollama",
                "config": {
                    "model": settings.memory_mem0_embedder_model,
                    "ollama_base_url": settings.ollama_base_url,
                },
            },
        }
        return Memory.from_config(config)


class MemoryService:
    def __init__(
        self,
        *,
        settings: Settings,
        long_term_provider: Any | None = None,
    ) -> None:
        self.settings = settings
        self.long_term_provider = long_term_provider

    def build_scope(self, message: DingTalkIncomingMessage, *, thread_id: str) -> MemoryScope:
        sender = message.sender_staff_id or "anonymous"
        if message.is_private_chat:
            user_id = f"dingtalk:private:u:{sender}"
        else:
            user_id = f"dingtalk:g:{message.conversation_id}:u:{sender}"
        return MemoryScope(
            user_id=user_id,
            agent_id=MEMORY_AGENT_ID,
            run_id=thread_id,
            conversation_id=message.conversation_id,
            sender_staff_id=message.sender_staff_id,
        )

    def load_context(self, message: DingTalkIncomingMessage, *, thread_id: str) -> MemoryContext:
        scope = self.build_scope(message, thread_id=thread_id)
        context = MemoryContext(scope=scope)
        if not self.settings.memory_enabled:
            return context
        if self.settings.memory_short_term_enabled:
            context.short_term_turns = self._load_short_term(scope)
        provider = self._provider()
        if provider is None and self.settings.memory_long_term_provider == "mem0":
            context.warnings.append("long_term_unavailable")
        if provider is not None and message.text_content.strip():
            try:
                context.long_term_memories = provider.search(
                    query=message.text_content,
                    scope=scope,
                    top_k=self.settings.memory_top_k,
                )
            except Exception:
                context.long_term_memories = []
                context.warnings.append("long_term_error")
        return context

    def record_turn(self, state: dict[str, Any]) -> MemoryWriteDecision:
        message = state.get("message")
        if not isinstance(message, DingTalkIncomingMessage):
            return MemoryWriteDecision(skipped_reason="message_missing")
        thread_id = str(state.get("thread_id") or "")
        if not thread_id:
            return MemoryWriteDecision(skipped_reason="thread_id_missing")
        if not self.settings.memory_enabled:
            return MemoryWriteDecision(skipped_reason="memory_disabled")

        scope = self.build_scope(message, thread_id=thread_id)
        decision = MemoryWriteDecision()
        if self.settings.memory_short_term_enabled and self._can_write_short_term(state):
            self._write_short_term(state, scope)
            decision.short_term_written = True

        skip_reason = self._long_term_skip_reason(state)
        provider = self._provider()
        if skip_reason is not None:
            decision.skipped_reason = skip_reason
            return decision
        if provider is None:
            decision.skipped_reason = "long_term_disabled"
            return decision
        try:
            provider.add(
                messages=self._messages_for_long_term(state),
                scope=scope,
                metadata=self._metadata_for_long_term(state, scope),
            )
            decision.long_term_written = True
        except Exception:
            decision.skipped_reason = "long_term_error"
        return decision

    def delete_scope(
        self,
        message: DingTalkIncomingMessage,
        *,
        thread_id: str,
    ) -> dict[str, Any]:
        scope = self.build_scope(message, thread_id=thread_id)
        short_term_deleted = 0
        if self.settings.memory_enabled and self.settings.memory_short_term_enabled:
            init_database(self.settings)
            engine = get_engine(self.settings.database_url)
            with MemoryTurnRepository.session_scope(engine) as session:
                short_term_deleted = MemoryTurnRepository(session).delete_scope(
                    conversation_id=scope.conversation_id,
                    sender_staff_id=scope.sender_staff_id,
                )
        long_term_deleted = False
        provider = self._provider()
        if provider is not None:
            provider.delete_scope(scope=scope)
            long_term_deleted = True
        return {
            "scope": scope,
            "short_term_deleted": short_term_deleted,
            "long_term_deleted": long_term_deleted,
        }

    def _load_short_term(self, scope: MemoryScope) -> list[dict[str, str | None]]:
        init_database(self.settings)
        engine = get_engine(self.settings.database_url)
        with MemoryTurnRepository.session_scope(engine) as session:
            turns = MemoryTurnRepository(session).list_recent(
                conversation_id=scope.conversation_id,
                sender_staff_id=scope.sender_staff_id,
                limit=self.settings.memory_max_context_turns,
            )
            return [
                {
                    "user_text": turn.user_text,
                    "assistant_text": turn.assistant_text,
                    "tool_name": turn.tool_name,
                }
                for turn in turns
            ]

    def _write_short_term(self, state: dict[str, Any], scope: MemoryScope) -> None:
        message = state["message"]
        init_database(self.settings)
        engine = get_engine(self.settings.database_url)
        with MemoryTurnRepository.session_scope(engine) as session:
            MemoryTurnRepository(session).create_turn(
                conversation_id=scope.conversation_id,
                conversation_type=message.conversation_type,
                sender_staff_id=scope.sender_staff_id,
                thread_id=scope.run_id,
                user_text=str(state.get("text") or message.text_content),
                assistant_text=str(state.get("final_reply") or ""),
                tool_name=self._tool_name(state),
            )

    def _provider(self) -> Any | None:
        if not self.settings.memory_enabled:
            return None
        if self.settings.memory_long_term_provider != "mem0":
            return None
        if self.long_term_provider is None:
            try:
                self.long_term_provider = Mem0LongTermMemoryProvider(settings=self.settings)
            except Exception:
                return None
        return self.long_term_provider

    @staticmethod
    def _can_write_short_term(state: dict[str, Any]) -> bool:
        if state.get("error_code"):
            return False
        if MemoryService._tool_name(state) == "forget_current_memory":
            return False
        return bool(state.get("text") and state.get("final_reply"))

    def _long_term_skip_reason(self, state: dict[str, Any]) -> str | None:
        if not self._can_write_short_term(state):
            return "missing_turn"
        decision = state.get("policy_decision")
        if isinstance(decision, PolicyDecision) and not decision.allowed:
            return "policy_denied"
        plan = state.get("plan")
        risk_level = self._risk_level(plan)
        if risk_level in {"L3", "L4"}:
            return "high_risk"
        tool_name = self._tool_name(state)
        if tool_name in SENSITIVE_TOOL_NAMES or tool_name == "forget_current_memory":
            return "sensitive_tool"
        text = f"{state.get('text') or ''}\n{state.get('final_reply') or ''}"
        if SENSITIVE_TEXT_PATTERN.search(text):
            return "sensitive_text"
        result = state.get("tool_result")
        if isinstance(result, ToolResult) and not result.ok:
            return "tool_failed"
        return None

    @staticmethod
    def _messages_for_long_term(state: dict[str, Any]) -> list[dict[str, str]]:
        return [
            {"role": "user", "content": str(state.get("text") or "")[:4000]},
            {"role": "assistant", "content": str(state.get("final_reply") or "")[:4000]},
        ]

    @staticmethod
    def _metadata_for_long_term(state: dict[str, Any], scope: MemoryScope) -> dict[str, Any]:
        return {
            "source": "dingtalk_agent",
            "conversation_id": scope.conversation_id,
            "sender_staff_id": scope.sender_staff_id,
            "tool_name": MemoryService._tool_name(state),
        }

    @staticmethod
    def _tool_name(state: dict[str, Any]) -> str | None:
        plan = state.get("plan")
        if isinstance(plan, PlanResponse):
            return plan.tool_name
        if isinstance(plan, dict):
            return plan.get("tool_name")
        result = state.get("tool_result")
        if isinstance(result, ToolResult):
            return result.tool_name
        return None

    @staticmethod
    def _risk_level(plan: Any) -> str | None:
        if isinstance(plan, PlanResponse):
            return plan.risk_level
        if isinstance(plan, dict):
            value = plan.get("risk_level")
            return str(value) if value is not None else None
        return None
