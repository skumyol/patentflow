from procrastinate import App, PsycopgConnector

from app.core.settings import settings

procrastinate_app = App(
    connector=PsycopgConnector(
        conninfo=settings.procrastinate_database_url,
    ),
    worker_defaults={"queues": ["ocr_high", "ai_draft", "email"]},
)
