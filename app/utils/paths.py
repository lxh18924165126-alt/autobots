from pathlib import Path


def ensure_child_path(root: Path, candidate: Path) -> Path:
    resolved_root = root.resolve()
    resolved_candidate = candidate.resolve()
    if resolved_root not in resolved_candidate.parents and resolved_candidate != resolved_root:
        raise ValueError("candidate path must stay under root")
    return resolved_candidate
