import asyncio
from unittest.mock import Mock, patch

from app.main import app, lifespan


def test_lifespan_releases_startup_resources():
    db = Mock()
    with (
        patch("app.main.video_processor.start") as processor_start,
        patch("app.main.video_processor.shutdown") as processor_shutdown,
        patch("app.main.ocr_service.close") as ocr_close,
        patch("app.main.engine.dispose") as engine_dispose,
        patch("app.main.Base.metadata.create_all"),
        patch("app.main.migrate_db_columns"),
        patch("app.main.SessionLocal", return_value=db),
        patch("app.main.seed_initial_data_if_empty"),
    ):
        async def run_lifespan():
            async with lifespan(app):
                pass

        asyncio.run(run_lifespan())

    processor_start.assert_called_once_with()
    processor_shutdown.assert_called_once_with()
    ocr_close.assert_called_once_with()
    engine_dispose.assert_called_once_with()
    db.close.assert_called_once_with()
