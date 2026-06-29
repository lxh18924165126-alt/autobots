import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    from app.core.config import get_settings
    from app.storage.db import init_database

    settings = get_settings()
    db_path = init_database(settings)
    print(f"initialized database: {db_path}")
    print("ensured runtime dirs: data, logs, workspace")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
