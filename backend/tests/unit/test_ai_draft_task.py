"""Unit tests for the AI draft Procrastinate task.

Per spec 005-ai-drafts.md: mocked LLM call, asserts persistence shape.
Tests cover success path, unknown template failure, and LLM error path.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.ai_draft import UnknownTemplateError


class TestAIDraftTaskSuccess:
    @patch("app.tasks._get_worker_session")
    def test_successful_draft_generation(self, mock_session_fn):
        from app.tasks import generate_ai_draft

        firm_id = uuid.uuid4()
        draft_id = uuid.uuid4()
        file_id = uuid.uuid4()

        mock_db = MagicMock()
        mock_session_fn.return_value = mock_db

        mock_draft = MagicMock()
        mock_file = MagicMock()
        mock_file.application_no = "2024/00001"
        mock_file.title = "Test Patent"
        mock_file.applicant = "Test Applicant"

        # get_one returns draft first, then file
        mock_db.get_one.side_effect = [mock_draft, mock_file]

        with patch("app.tasks.build_prompt") as mock_build, \
             patch("app.tasks.generate", new_callable=AsyncMock) as mock_generate, \
             patch("app.tasks.notify_draft_ready") as mock_notify:
            mock_build.return_value = "test prompt"
            mock_generate.return_value = ("Generated draft text", 150)

            generate_ai_draft(
                str(draft_id), str(file_id), str(firm_id),
                "itiraz", {"deadline_date": "01.09.2024"},
            )

        assert mock_draft.output_text == "Generated draft text"
        assert mock_draft.token_usage == 150
        assert mock_draft.status == "ready"
        mock_db.commit.assert_called_once()
        mock_notify.assert_called_once_with(str(firm_id), str(draft_id), str(file_id))


class TestAIDraftTaskUnknownTemplate:
    @patch("app.tasks._get_worker_session")
    def test_unknown_template_marks_failed(self, mock_session_fn):
        from app.tasks import generate_ai_draft

        firm_id = uuid.uuid4()
        draft_id = uuid.uuid4()
        file_id = uuid.uuid4()

        mock_db = MagicMock()
        mock_session_fn.return_value = mock_db

        mock_draft = MagicMock()
        mock_file = MagicMock()
        # First two calls: initial load of draft + file
        # Third call: re-load draft after rollback in error handler
        mock_db.get_one.side_effect = [mock_draft, mock_file, mock_draft]

        with patch("app.tasks.build_prompt") as mock_build, \
             patch("app.tasks.notify_draft_ready") as mock_notify:
            mock_build.side_effect = UnknownTemplateError(
                "Unknown template_name: 'unknown'. Available: email, itiraz, savunma"
            )

            with pytest.raises(UnknownTemplateError):
                generate_ai_draft(
                    str(draft_id), str(file_id), str(firm_id),
                    "unknown", {},
                )

        assert mock_db.rollback.called
        assert mock_draft.status == "failed"
        assert "Unknown template_name" in mock_draft.output_text
        # The UI only learns a draft died from this notification -- without it
        # the draft box sits on "pending" forever.
        mock_notify.assert_called_once_with(
            str(firm_id), str(draft_id), str(file_id), "failed"
        )


class TestAIDraftTaskLLMError:
    @patch("app.tasks._get_worker_session")
    def test_llm_error_marks_failed(self, mock_session_fn):
        from app.tasks import generate_ai_draft

        firm_id = uuid.uuid4()
        draft_id = uuid.uuid4()
        file_id = uuid.uuid4()

        mock_db = MagicMock()
        mock_session_fn.return_value = mock_db

        mock_draft = MagicMock()
        mock_file = MagicMock()
        # First two calls: initial load of draft + file
        # Third call: re-load draft after rollback in error handler
        mock_db.get_one.side_effect = [mock_draft, mock_file, mock_draft]

        with patch("app.tasks.build_prompt", return_value="prompt"), \
             patch("app.tasks.generate", new_callable=AsyncMock) as mock_generate, \
             patch("app.tasks.notify_draft_ready") as mock_notify:
            mock_generate.side_effect = RuntimeError("LLM API timeout")

            with pytest.raises(RuntimeError):
                generate_ai_draft(
                    str(draft_id), str(file_id), str(firm_id),
                    "savunma", {},
                )

        assert mock_db.rollback.called
        assert mock_draft.status == "failed"
        mock_db.commit.assert_called()
        mock_notify.assert_called_once_with(
            str(firm_id), str(draft_id), str(file_id), "failed"
        )


class TestAIDraftModelShape:
    def test_no_user_feedback_column(self):
        """Per spec 005: no user_feedback column on ai_drafts.
        Feedback lives only in the user_feedback table."""
        from app.models import AIDraft

        columns = {c.name for c in AIDraft.__table__.columns}
        assert "user_feedback" not in columns
        assert "output_text" in columns
        assert "token_usage" in columns
        assert "template_name" in columns
        assert "status" in columns
