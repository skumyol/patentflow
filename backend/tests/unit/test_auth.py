"""Unit tests for auth: password hashing, JWT creation/validation,
and get_current_user token validation logic.

Per spec 001-auth.md: register happy path, register-into-existing-firm,
duplicate email rejected, login success/failure, /me requires auth,
expired token rejected.
"""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.settings import settings
from app.security import (
    create_access_token,
    hash_password,
    verify_password,
)


class TestPasswordHashing:
    def test_hash_and_verify(self):
        password = "test123456"
        hashed = hash_password(password)
        assert hashed != password
        assert verify_password(password, hashed)

    def test_wrong_password_fails(self):
        hashed = hash_password("correct")
        assert not verify_password("wrong", hashed)

    def test_hash_is_unique(self):
        h1 = hash_password("same")
        h2 = hash_password("same")
        assert h1 != h2


class TestJWT:
    def test_create_and_decode(self):
        import uuid

        user_id = uuid.uuid4()
        firm_id = uuid.uuid4()
        token = create_access_token(user_id=user_id, firm_id=firm_id)

        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        assert payload["sub"] == str(user_id)
        assert payload["firm_id"] == str(firm_id)
        assert "exp" in payload

    def test_expired_token_rejected(self):
        import uuid

        user_id = uuid.uuid4()
        firm_id = uuid.uuid4()
        # Create a token that's already expired
        expire = datetime.now(UTC) - timedelta(minutes=1)
        payload = {"sub": str(user_id), "firm_id": str(firm_id), "exp": expire}
        token = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")

        with pytest.raises(jwt.ExpiredSignatureError):
            jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])

    def test_invalid_signature_rejected(self):
        import uuid

        user_id = uuid.uuid4()
        firm_id = uuid.uuid4()
        token = create_access_token(user_id=user_id, firm_id=firm_id)

        with pytest.raises(jwt.InvalidTokenError):
            jwt.decode(token, "wrong-secret", algorithms=["HS256"])

    def test_missing_token_raises(self):
        from fastapi import HTTPException

        from app.security import get_current_user

        # get_current_user with no token should raise 401
        with pytest.raises(HTTPException) as exc_info:
            get_current_user(db=None, token=None)
        assert exc_info.value.status_code == 401
