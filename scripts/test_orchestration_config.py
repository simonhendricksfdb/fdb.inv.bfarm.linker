from __future__ import annotations

from orchestration.handlers import bfarmLookupBatch
from orchestration.setup import configure_orchestration


def main() -> None:
    print("Orchestration setup imported successfully")
    print("Handler imported successfully:", bfarmLookupBatch)

    task_handler = configure_orchestration()

    try:
        print(
            "TaskHandler configured successfully:",
            type(task_handler).__name__,
        )
    finally:
        task_handler.stop_processes()


if __name__ == "__main__":
    main()
