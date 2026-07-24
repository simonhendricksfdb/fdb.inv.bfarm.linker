from conductor.client.automator.task_handler import TaskHandler
from conductor.client.configuration.configuration import Configuration
from conductor.client.configuration.settings.authentication_settings import (
    AuthenticationSettings,
)


def get_orchestration_configuration() -> Configuration:
    auth_settings = AuthenticationSettings(
        key_id="REPLACE_WITH_ORKES_KEY_ID",
        key_secret="REPLACE_WITH_ORKES_KEY_SECRET",
    )

    return Configuration(
        debug=False,
        base_url="https://fdb-prod.orkesconductor.io",
        authentication_settings=auth_settings,
    )

def configure_orchestration() -> TaskHandler:
    return TaskHandler(
        workers=[],
        configuration=get_orchestration_configuration(),
        scan_for_annotated_workers=True,
        import_modules=[
            "orchestration.handlers",
        ],
    )
