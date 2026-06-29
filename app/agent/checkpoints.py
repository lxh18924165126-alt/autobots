import sqlite3

from langgraph.checkpoint.memory import MemorySaver

from app.core.config import Settings


def build_checkpointer(settings: Settings):
    if settings.langgraph_checkpoint_mode == "sqlite":
        try:
            from langgraph.checkpoint.sqlite import SqliteSaver

            connection = sqlite3.connect(
                settings.langgraph_sqlite_checkpoint_path,
                check_same_thread=False,
            )
            return SqliteSaver(connection)
        except Exception:
            # TODO: Revisit SQLite checkpoint API compatibility after deployment target is fixed.
            return MemorySaver()
    return MemorySaver()
