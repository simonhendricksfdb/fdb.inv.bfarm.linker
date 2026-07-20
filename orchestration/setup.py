from conductor.client.automator.task_handler import TaskHandler
from conductor.client.configuration.configuration import Configuration
from conductor.client.configuration.settings.authentication_settings import (
    AuthenticationSettings,
)


def configure_orchestration() -> TaskHandler:
    auth_settings = AuthenticationSettings(
        key_id="57b63c51-97b9-11f0-a505-365f3f647621",
        key_secret="umZ3Lm7SfdhzwEJnhmMjtJElHBlz5cENxE4gE35D5iFra7tS",
    )

    api_config = Configuration(
        debug=False,
        base_url="https://fdb-prod.orkesconductor.io",
        authentication_settings=auth_settings,
    )

    task_handler = TaskHandler(
        workers=[],
        configuration=api_config,
        scan_for_annotated_workers=True,
        import_modules=[
            "orchestration.handlers",
        ],
    )

    return task_handler
