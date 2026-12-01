"""End-to-end and unit tests for the Team Availability Tracker."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from email.parser import Parser
from pathlib import Path

import app
import db


class _InMemorySocket:
    """Minimal socket adapter for driving BaseHTTPRequestHandler in memory."""

    def __init__(self, raw_request: bytes) -> None:
        self._rfile = io.BytesIO(raw_request)
        self.wfile = io.BytesIO()

    def makefile(self, mode: str, *_args, **_kwargs):
        if "r" in mode:
            return self._rfile
        return self.wfile

    def sendall(self, data: bytes) -> None:
        self.wfile.write(data)

    def close(self) -> None:
        pass


class _DummyServer:
    """Minimal server stub required by BaseHTTPRequestHandler."""

    server_name = "127.0.0.1"
    server_port = 8000


class AvailabilityTrackerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_availability.db"
        db.init_db(db_path=self.db_path, seed=True)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _dispatch_once(
        self,
        path: str,
        method: str = "GET",
        json_body: dict | None = None,
    ) -> tuple[int, str, dict[str, str]]:
        body_bytes = b""
        header_lines = [f"{method} {path} HTTP/1.1", "Host: 127.0.0.1:8000"]
        if json_body is not None:
            body_bytes = json.dumps(json_body).encode("utf-8")
            header_lines.append("Content-Type: application/json")
        header_lines.append(f"Content-Length: {len(body_bytes)}")
        raw_request = ("\r\n".join(header_lines) + "\r\n\r\n").encode("utf-8") + body_bytes

        sock = _InMemorySocket(raw_request)
        app.AvailabilityRequestHandler(
            sock,
            ("127.0.0.1", 12345),
            _DummyServer(),
            db_path=self.db_path,
        )
        raw_response = sock.wfile.getvalue()
        head, _, body = raw_response.partition(b"\r\n\r\n")
        head_lines = head.decode("iso-8859-1").split("\r\n")
        status_code = int(head_lines[0].split(" ", 2)[1])
        headers = dict(Parser().parsestr("\r\n".join(head_lines[1:])).items())
        return status_code, body.decode("utf-8"), headers

    def _request(
        self,
        path: str,
        method: str = "GET",
        json_body: dict | None = None,
    ) -> tuple[int, str, dict[str, str]]:
        status, body, headers = self._dispatch_once(path, method=method, json_body=json_body)
        if status in {301, 302, 303, 307, 308} and "Location" in headers:
            return self._dispatch_once(headers["Location"], method="GET")
        return status, body, headers

    def test_seed_initializes_boolean_availability_and_summary(self) -> None:
        status, body, _ = self._request("/api/users")
        self.assertEqual(status, 200)
        payload = json.loads(body)

        users = payload["users"]
        self.assertEqual(len(users), len(db.SEED_USERS))
        for user in users:
            self.assertIsInstance(user["is_available"], bool)

        summary = payload["summary"]
        self.assertEqual(summary["total"], 8)
        self.assertEqual(summary["available"], 5)
        self.assertEqual(summary["unavailable"], 3)

    def test_patch_updates_sqlite_boolean_and_reflects_in_html(self) -> None:
        # User 1 (Aarav Mehta) starts available (True)
        status, body, _ = self._request(
            "/api/users/1/availability",
            method="PATCH",
            json_body={"is_available": False},
        )
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertFalse(payload["user"]["is_available"])
        self.assertEqual(payload["summary"]["available"], 4)
        self.assertEqual(payload["summary"]["unavailable"], 4)

        # Verify SQLite directly
        persisted = db.get_user(1, db_path=self.db_path)
        self.assertIsNotNone(persisted)
        assert persisted is not None
        self.assertIs(persisted["is_available"], False)

        # Verify server-side conditional HTML rendering reflects the updated DB state
        html_status, html_body, _ = self._request("/?status=unavailable")
        self.assertEqual(html_status, 200)
        self.assertIn("Aarav Mehta", html_body)
        self.assertIn('data-user-id="1"', html_body)
        self.assertIn('class="user-card is-unavailable"', html_body)

        # Toggle back to True and verify
        status, body, _ = self._request(
            "/api/users/1/availability",
            method="PATCH",
            json_body={"is_available": True},
        )
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["user"]["is_available"])

        html_status, avail_html, _ = self._request("/?status=available")
        self.assertEqual(html_status, 200)
        self.assertIn("Aarav Mehta", avail_html)
        self.assertIn('class="user-card is-available"', avail_html)

    def test_rejects_non_boolean_payload_and_missing_user(self) -> None:
        status, body, _ = self._request(
            "/api/users/1/availability",
            method="PATCH",
            json_body={"is_available": "true"},
        )
        self.assertEqual(status, 400)
        self.assertIn("strict boolean", json.loads(body)["error"])

        status, _, _ = self._request(
            "/api/users/9999/availability",
            method="PATCH",
            json_body={"is_available": False},
        )
        self.assertEqual(status, 404)

    def test_post_create_user_and_static_assets(self) -> None:
        status, body, _ = self._request(
            "/api/users",
            method="POST",
            json_body={
                "name": "Jordan Lee",
                "role": "Staff Engineer",
                "department": "Platform",
                "is_available": False,
            },
        )
        self.assertEqual(status, 201)
        payload = json.loads(body)
        self.assertEqual(payload["user"]["name"], "Jordan Lee")
        self.assertIs(payload["user"]["is_available"], False)
        self.assertEqual(payload["summary"]["total"], 9)

        css_status, css_body, css_headers = self._request("/static/styles.css")
        self.assertEqual(css_status, 200)
        self.assertIn("text/css", css_headers["Content-Type"])
        self.assertIn(".user-card.is-available", css_body)

        js_status, js_body, js_headers = self._request("/static/app.js")
        self.assertEqual(js_status, 200)
        self.assertIn("application/javascript", js_headers["Content-Type"])
        self.assertIn("/api/users/", js_body)

    def test_form_fallback_toggle_updates_database(self) -> None:
        before = db.get_user(3, db_path=self.db_path)
        assert before is not None
        self.assertIs(before["is_available"], False)

        # Follow 303 redirect to GET /
        status, html_body, _ = self._request("/users/3/toggle", method="POST")
        self.assertEqual(status, 200)
        after = db.get_user(3, db_path=self.db_path)
        assert after is not None
        self.assertIs(after["is_available"], True)
        self.assertIn("Liam O&#x27;Connor", html_body)

    def test_empty_state_rendered_when_no_users_match_filter(self) -> None:
        status, html_body, _ = self._request("/?q=nonexistent-person")
        self.assertEqual(status, 200)
        self.assertIn('id="empty-state" class="empty-state"', html_body)
        self.assertNotIn("is-hidden", html_body.split('id="empty-state"')[1].split(">")[0])


if __name__ == "__main__":
    unittest.main()
