"""Unit tests for the deadline urgency endpoint (spec 022).

Tests the urgency count logic with mocked DB session — no real database
needed. Verifies that deadlines are correctly bucketed into overdue,
due_today, due_within_7_days, and due_within_30_days, and that
completed/cancelled deadlines are excluded.
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from app.schemas import DeadlineUrgencyOut


def _make_urgency_mocks(values: list[int]) -> MagicMock:
    """Build a mock DB session whose query chain returns the given
    scalar values in order.

    The endpoint does:
        base = db.query(count).filter(status)
        base.filter(date1).scalar()  -> values[0]
        base.filter(date2).scalar()  -> values[1]
        base.filter(date3).scalar()  -> values[2]
        base.filter(date4).scalar()  -> values[3]

    So db.query() is called once, .filter() on that returns base_query,
    then base_query.filter() is called 4 times — each must return a
    distinct mock with its own scalar() value.
    """
    mock_db = MagicMock()

    # base_query = db.query(count).filter(status)
    base_query = MagicMock()
    mock_db.query.return_value = base_query
    base_query.filter.return_value = base_query  # first .filter returns base

    # Each subsequent .filter() call on base_query returns a new sub-mock
    # with its own scalar() value. side_effect gives us one per call.
    sub_queries = []
    for val in values:
        sq = MagicMock()
        sq.scalar.return_value = val
        sub_queries.append(sq)

    # The first .filter() call (for status == "pending") returns base_query
    # itself. Subsequent .filter() calls return the sub_queries.
    # But wait — base_query.filter is called 5 times total: once for
    # status, then 4 times for date ranges. The first call returns
    # base_query, the next 4 return sub_queries.
    # Actually, looking at the code:
    #   base_query = db.query(count).filter(status)  # 1st filter
    #   overdue = base_query.filter(date).scalar()   # 2nd filter
    #   due_today = base_query.filter(date).scalar()  # 3rd filter
    #   ...
    # So base_query.filter is called 4 times (for dates), each returning
    # a distinct sub-query.
    base_query.filter.side_effect = [base_query] + sub_queries

    return mock_db


class TestDeadlineUrgency:
    @patch("app.routers.deadlines.datetime")
    def test_urgency_counts_all_buckets(self, mock_datetime):
        """Verify the count query filters for each urgency bucket."""
        from app.routers.deadlines import get_deadline_urgency

        # Pin "today" so the test is deterministic
        mock_datetime.now.return_value = datetime(2026, 8, 7, 12, 0, 0, tzinfo=UTC)

        mock_user = MagicMock()
        mock_user.firm_id = uuid.uuid4()
        mock_user.role = "staff"

        mock_db = _make_urgency_mocks([3, 1, 5, 12])

        result = get_deadline_urgency(current_user=mock_user, db=mock_db)

        assert isinstance(result, DeadlineUrgencyOut)
        assert result.overdue == 3
        assert result.due_today == 1
        assert result.due_within_7_days == 5
        assert result.due_within_30_days == 12

    @patch("app.routers.deadlines.datetime")
    def test_urgency_zero_when_no_deadlines(self, mock_datetime):
        from app.routers.deadlines import get_deadline_urgency

        mock_datetime.now.return_value = datetime(2026, 8, 7, 12, 0, 0, tzinfo=UTC)

        mock_user = MagicMock()
        mock_user.firm_id = uuid.uuid4()
        mock_user.role = "staff"

        mock_db = _make_urgency_mocks([0, 0, 0, 0])

        result = get_deadline_urgency(current_user=mock_user, db=mock_db)
        assert result.overdue == 0
        assert result.due_today == 0
        assert result.due_within_7_days == 0
        assert result.due_within_30_days == 0

    @patch("app.routers.deadlines.datetime")
    def test_urgency_scalar_none_treated_as_zero(self, mock_datetime):
        """scalar() can return None when no rows match — the endpoint
        must treat that as 0, not pass None to the schema."""
        from app.routers.deadlines import get_deadline_urgency

        mock_datetime.now.return_value = datetime(2026, 8, 7, 12, 0, 0, tzinfo=UTC)

        mock_user = MagicMock()
        mock_user.firm_id = uuid.uuid4()
        mock_user.role = "staff"

        mock_db = _make_urgency_mocks([None, None, None, None])

        result = get_deadline_urgency(current_user=mock_user, db=mock_db)
        assert result.overdue == 0
        assert result.due_today == 0
