"""The names the routers defer must be names the worker can resolve.

This is the check that was missing when both routers deferred bare function
names ("generate_ai_draft") while Procrastinate had registered them under their
fully qualified paths ("app.tasks.generate_ai_draft"). Every upload and every
draft request enqueued a job the worker rejected with TaskNotFound, so
documents were never OCR'd and drafts sat on "pending" forever -- and nothing
in the suite noticed, because both routers returned 201 exactly as expected.
"""

from app.tasks import (
    fetch_and_persist_etebs,
    generate_ai_draft,
    process_document_ocr,
    process_etebs_downloads,
    procrastinate_app,
)

ALL_TASKS = (
    process_document_ocr,
    generate_ai_draft,
    fetch_and_persist_etebs,
    process_etebs_downloads,
)


class TestTaskRegistration:
    def test_tasks_are_registered_under_the_names_they_expose(self):
        """`.name` is what `.defer()` writes into the queue, and
        `app.tasks` is what the worker looks up. They have to agree."""
        for task in ALL_TASKS:
            assert task.name in procrastinate_app.tasks, (
                f"{task.name!r} is not registered; the worker would raise "
                f"TaskNotFound. Registered: {sorted(procrastinate_app.tasks)}"
            )

    def test_task_names_are_fully_qualified(self):
        """Guards the specific mistake: a bare function name looks plausible
        and defers without error, but never resolves at the worker."""
        for task in ALL_TASKS:
            assert task.name == f"app.tasks.{task.func.__name__}"

    def test_routers_defer_via_the_task_objects(self):
        """Deferring by string re-opens the gap, so keep the routers on the
        task objects."""
        import inspect

        from app.routers import drafts, files

        for module in (drafts, files):
            # Comments stripped -- the comments explaining this very mistake
            # name the call, and matching those would be self-defeating.
            code = "\n".join(
                line
                for line in inspect.getsource(module).splitlines()
                if not line.lstrip().startswith("#")
            )
            assert "configure_task(" not in code, (
                f"{module.__name__} defers by string name; use the task object "
                "so the name cannot drift from what the worker registers."
            )
