from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class PolicyConfig(BaseModel):
    users: dict[str, dict[str, Any]] = Field(default_factory=dict)
    groups: dict[str, dict[str, Any]] = Field(default_factory=dict)
    risk: dict[str, dict[str, Any]] = Field(default_factory=dict)
    group_settings: dict[str, dict[str, Any]] = Field(default_factory=dict)


class PolicyLoader:
    @staticmethod
    def from_files(policy_path: Path | str, groups_path: Path | str) -> PolicyConfig:
        policy_path = Path(policy_path)
        groups_path = Path(groups_path)
        policy_payload = yaml.safe_load(policy_path.read_text(encoding="utf-8")) or {}
        groups_payload = yaml.safe_load(groups_path.read_text(encoding="utf-8")) or {}
        return PolicyConfig(
            users=policy_payload.get("users", {}),
            groups=policy_payload.get("groups", {}),
            risk=policy_payload.get("risk", {}),
            group_settings=groups_payload.get("groups", {}),
        )
