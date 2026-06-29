from typing import Literal

from pydantic import BaseModel, Field


class ApprovalResultPayload(BaseModel):
    request_no: str
    status: Literal["approved", "rejected", "APPROVED", "REJECTED"]
    activation_codes: list[str] = Field(default_factory=list)
    reject_reason: str | None = None
    result_summary: str | None = None
    external_request_id: str | None = None

    @property
    def normalized_status(self) -> str:
        return self.status.upper()
