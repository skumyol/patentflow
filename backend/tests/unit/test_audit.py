"""Unit test for the record_audit helper (spec 014).

Pure, no DB: asserts the helper builds the right row and does not flush on
its own (the caller's transaction boundary is what commits it, so a failed
action rolls the audit row back too). The RLS and 403/404 behaviour lives in
the integration test.
"""

import uuid
from unittest.mock import MagicMock

from app.audit import record_audit
from app.models import AuditEvent
from app.security import CurrentUser


def test_record_audit_adds_row_without_flushing():
    db = MagicMock()
    firm_id = uuid.uuid4()
    actor = CurrentUser(id=uuid.uuid4(), firm_id=firm_id, email="a@b.com")
    target_id = uuid.uuid4()

    record_audit(
        db,
        firm_id=firm_id,
        actor=actor,
        action="file.create",
        target_type="patent_file",
        target_id=target_id,
        metadata={"application_no": "2024/0001"},
    )

    db.add.assert_called_once()
    db.flush.assert_not_called()  # the caller's flush/commit covers it
    row = db.add.call_args.args[0]
    assert isinstance(row, AuditEvent)
    assert row.firm_id == firm_id
    assert row.actor_user_id == actor.id
    assert row.action == "file.create"
    assert row.target_type == "patent_file"
    assert row.target_id == target_id
    assert row.payload == {"application_no": "2024/0001"}


def test_record_audit_system_action_has_null_actor():
    db = MagicMock()
    firm_id = uuid.uuid4()

    record_audit(
        db,
        firm_id=firm_id,
        actor=None,
        action="deadline.create",
        target_type="deadline",
        target_id=uuid.uuid4(),
        metadata={"source": "extraction"},
    )

    row = db.add.call_args.args[0]
    assert row.actor_user_id is None
    assert row.payload == {"source": "extraction"}


def test_record_audit_defaults_empty_metadata():
    db = MagicMock()
    record_audit(
        db,
        firm_id=uuid.uuid4(),
        actor=None,
        action="password.change",
        target_type="user",
        target_id=uuid.uuid4(),
    )
    row = db.add.call_args.args[0]
    assert row.payload == {}
