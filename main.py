from __future__ import annotations

from orchestration.setup import configure_orchestration


def main() -> None:
    print("Starting BfArM Orkes worker...")
    print("Polling for task: bfarmLookupBatch")
    print("Press Ctrl+C to stop.")

    task_handler = configure_orchestration()

    try:
        task_handler.start_processes()
        task_handler.join_processes()

    except KeyboardInterrupt:
        print("\nStopping BfArM worker...")

    finally:
        task_handler.stop_processes()


if __name__ == "__main__":
    main()
