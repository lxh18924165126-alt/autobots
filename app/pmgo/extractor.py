from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any


@dataclass(frozen=True)
class PmgoProjectCandidate:
    project_id: str
    project_name: str
    score: float


@dataclass(frozen=True)
class PmgoProjectExtraction:
    project_id: str | None
    project_name: str | None
    confidence: float
    reason: str
    candidates: tuple[PmgoProjectCandidate, ...] = ()


class PmgoProjectExtractor:
    def extract(
        self,
        *,
        message_text: str,
        conversation_title: str,
        projects: list[dict[str, Any]],
    ) -> PmgoProjectExtraction:
        haystack = f"{message_text}\n{conversation_title}".lower()
        scored_projects: list[PmgoProjectCandidate] = []
        for project in projects:
            project_name = str(project.get("projectName") or "")
            project_id = str(project.get("projectId") or "")
            if not project_name or project_id == "PROJECT-UNKNOWN":
                continue
            project_name_lower = project_name.lower()
            if project_name_lower and project_name_lower in haystack:
                score = 0.95
            else:
                score = max(
                    SequenceMatcher(None, project_name_lower, message_text.lower()).ratio(),
                    SequenceMatcher(None, project_name_lower, conversation_title.lower()).ratio(),
                )
            if score > 0:
                scored_projects.append(
                    PmgoProjectCandidate(
                        project_id=project_id,
                        project_name=project_name,
                        score=score,
                    )
                )
        candidates = tuple(
            sorted(scored_projects, key=lambda candidate: candidate.score, reverse=True)[:3]
        )
        if not candidates:
            return PmgoProjectExtraction(
                project_id=None,
                project_name=None,
                confidence=0.0,
                reason="未命中项目",
            )
        best_project = candidates[0]
        return PmgoProjectExtraction(
            project_id=best_project.project_id,
            project_name=best_project.project_name,
            confidence=best_project.score,
            reason="根据消息和会话名称匹配项目",
            candidates=candidates,
        )
