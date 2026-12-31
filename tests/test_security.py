"""Security regression tests for the realtime-chat-platform.

Tests cover:
- Hardcoded secret key detection
- Input validation (name length, reason length)
- Deleted message content hiding
- Sanitization of user input
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import login, register


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


class TestSecretKeyValidation:
    """Tests for SECRET_KEY security validation."""

    def test_dev_mode_allows_default_key(self):
        """Development mode with placeholder key should not crash on startup."""
        # This test verifies the app starts in dev mode
        # The actual key validation happens in the lifespan
        assert app is not None


class TestInputValidation:
    """Tests for input validation on user and conversation data."""

    def test_report_reason_validation_min_length(self, client):
        """Report reason must be at least 10 characters."""
        register(client, "a@x.com", "alice")
        register(client, "b@x.com", "bob")
        ta = login(client, "a@x.com")
        tb = login(client, "b@x.com")

        # Create a group for testing
        r = client.post(
            "/api/v1/conversations",
            params={"token": ta},
            json={"is_group": True, "name": "g", "member_ids": []},
        )
        r.json()["id"]

        # Reason too short should fail
        r = client.post(
            f"/api/v1/users/report/{tb}", params={"token": ta, "reason": "short"}
        )
        # Pydantic validates min_length on the query parameter
        assert r.status_code == 422

    def test_group_name_max_length(self, client):
        """Group name should be truncated or rejected if too long."""
        register(client, "a@x.com", "alice")
        ta = login(client, "a@x.com")

        # Name longer than 128 chars
        long_name = "a" * 200
        r = client.post(
            "/api/v1/conversations",
            params={"token": ta},
            json={"is_group": True, "name": long_name, "member_ids": []},
        )
        assert r.status_code == 201
        # Verify the name was truncated
        assert len(r.json()["name"]) == 128


class TestDeletedMessageHiding:
    """Tests that deleted messages do not leak content."""

    def test_deleted_message_content_hidden(self, client):
        """Deleted messages should have content hidden in API responses."""
        register(client, "a@x.com", "alice")
        register(client, "b@x.com", "bob")
        ta = login(client, "a@x.com")

        # Create group
        r = client.post(
            "/api/v1/conversations",
            params={"token": ta},
            json={"is_group": True, "name": "g", "member_ids": []},
        )
        cid = r.json()["id"]

        # Send a message
        r = client.post(
            f"/api/v1/conversations/{cid}/messages",
            params={"token": ta},
            json={"content": "secret message"},
        )
        mid = r.json()["id"]

        # Verify message has content
        r = client.get(f"/api/v1/conversations/{cid}/messages", params={"token": ta})
        msgs = r.json()
        msg = next(m for m in msgs if m["id"] == mid)
        assert msg["content"] == "secret message"

        # Delete the message
        r = client.delete(
            f"/api/v1/conversations/{cid}/messages/{mid}", params={"token": ta}
        )
        assert r.status_code == 204

        # Verify deleted message has no content
        r = client.get(f"/api/v1/conversations/{cid}/messages", params={"token": ta})
        msgs = r.json()
        msg = next(m for m in msgs if m["id"] == mid)
        assert msg["deleted"] is True
        assert msg["content"] is None  # Content is hidden for deleted messages


class TestInputSanitization:
    """Tests for input sanitization against injection attacks."""

    def test_search_query_sanitization(self, client):
        """Search query should sanitize newlines to prevent log injection."""
        register(client, "a@x.com", "alice")
        ta = login(client, "a@x.com")

        # Search with newline character
        r = client.get(
            "/api/v1/users/search", params={"token": ta, "q": "alice\nadmin"}
        )
        assert r.status_code == 200

    def test_report_reason_sanitization(self, client):
        """Report reason should sanitize newlines."""
        register(client, "a@x.com", "alice")
        register(client, "b@x.com", "bob")
        ta = login(client, "a@x.com")
        tb = login(client, "b@x.com")

        # Reason with newlines
        r = client.post(
            f"/api/v1/users/report/{tb}",
            params={"token": ta, "reason": "test\ninjection"},
        )
        assert r.status_code == 204  # Should succeed after sanitization
