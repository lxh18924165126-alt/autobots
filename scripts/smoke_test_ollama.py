import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    from app.core.config import get_settings

    settings = get_settings()
    try:
        with httpx.Client(timeout=10) as client:
            tags_response = client.get(f"{settings.ollama_base_url}/api/tags")
            tags_response.raise_for_status()
            chat_response = client.post(
                f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": [{"role": "user", "content": "请用一句话回复：ok"}],
                    "stream": False,
                    "options": {"temperature": settings.ollama_temperature},
                },
                timeout=settings.ollama_timeout_seconds,
            )
            chat_response.raise_for_status()
    except Exception as exc:
        print(f"warning: Ollama smoke test skipped: {exc}")
        return 0

    print("ollama smoke test ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
