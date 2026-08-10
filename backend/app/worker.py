"""Worker entrypoint that imports all task modules so their @app.task
decorators register before Procrastinate starts processing jobs.

The backend (main.py) does `import app.tasks` for the same reason. The
worker command uses this module as its --app target so both processes
share the same registration set.
"""
import app.tasks  # noqa: F401 -- side-effect: registers all tasks
from app.core.procrastinate import procrastinate_app

app = procrastinate_app
