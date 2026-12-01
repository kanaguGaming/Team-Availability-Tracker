"""Python HTTP server and API for the Team Availability Tracker dashboard."""

from __future__ import annotations

import html
import json
import re
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template
from typing import Any
from urllib.parse import parse_qs, urlparse

import db

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

AVATAR_PALETTE = (
    "#0f766e",
    "#7c3aed",
    "#2563eb",
    "#db2777",
    "#d97706",
    "#059669",
    "#4f46e5",
    "#0284c7",
)

MIME_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".json": "application/json; charset=utf-8",
}

USER_AVAILABILITY_RE = re.compile(r"^/api/users/(\d+)/availability$")
USER_FORM_TOGGLE_RE = re.compile(r"^/users/(\d+)/toggle$")


def get_initials(name: str) -> str:
    """Extract up to two uppercase initials from a user's display name."""
    parts = [part for part in name.strip().split() if part]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return f"{parts[0][0]}{parts[-1][0]}".upper()


def format_timestamp_label(iso_ts: str) -> str:
    """Format an ISO timestamp into a concise UTC label for initial HTML rendering."""
    return iso_ts.replace("T", " ").replace("+00:00", " UTC")


def render_user_row(user: dict[str, Any], active_status: str = "all") -> str:
    """Render a single user row with server-side conditional classes and toggle state."""
    is_available = bool(user["is_available"])
    user_id = int(user["id"])
    name = html.escape(user["name"])
    role = html.escape(user["role"])
    department = html.escape(user["department"])
    avatar_color = html.escape(user["avatar_color"])
    initials = html.escape(get_initials(user["name"]))
    updated_iso = html.escape(user["updated_at"])
    updated_label = html.escape(format_timestamp_label(user["updated_at"]))

    state_class = "is-available" if is_available else "is-unavailable"
    status_label = "Available" if is_available else "Unavailable"
    badge_class = "badge-available" if is_available else "badge-unavailable"
    checked_attr = " checked" if is_available else ""
    aria_checked = "true" if is_available else "false"
    action_redirect = html.escape(f"/users/{user_id}/toggle?status={active_status}")

    return f"""
    <article
      class="user-card {state_class}"
      data-user-id="{user_id}"
      data-available="{str(is_available).lower()}"
      data-name="{name.lower()}"
      data-role="{role.lower()}"
      data-department="{department.lower()}"
    >
      <div class="user-identity">
        <div class="avatar" style="background-color: {avatar_color};" aria-hidden="true">
          <span>{initials}</span>
          <span class="avatar-dot" data-role="avatar-dot"></span>
        </div>
        <div class="user-meta">
          <div class="user-name-row">
            <h2 class="user-name">{name}</h2>
            <span class="department-tag">{department}</span>
          </div>
          <p class="user-role">{role}</p>
        </div>
      </div>

      <div class="user-status-column">
        <span class="status-badge {badge_class}" data-role="status-badge">
          <span class="status-dot" aria-hidden="true"></span>
          <span data-role="status-text">{status_label}</span>
        </span>
        <time class="updated-at" datetime="{updated_iso}" data-role="updated-at">
          Synced {updated_label}
        </time>
      </div>

      <div class="user-toggle-column">
        <form class="toggle-form" method="post" action="{action_redirect}">
          <label class="switch" for="toggle-user-{user_id}">
            <input
              id="toggle-user-{user_id}"
              class="switch-input"
              type="checkbox"
              role="switch"
              aria-checked="{aria_checked}"
              aria-label="Toggle availability for {name}"
              data-user-id="{user_id}"{checked_attr}
            />
            <span class="switch-track" aria-hidden="true">
              <span class="switch-thumb"></span>
            </span>
            <span class="switch-state-text" data-role="switch-label">
              {"Online" if is_available else "Offline"}
            </span>
          </label>
          <noscript>
            <button type="submit" class="noscript-toggle-btn">Update</button>
          </noscript>
        </form>
      </div>
    </article>
    """


def render_dashboard_html(
    users: list[dict[str, Any]],
    active_status: str = "all",
    search_query: str = "",
) -> str:
    """Render the dashboard HTML page with server-side conditional state."""
    template_path = TEMPLATES_DIR / "index.html"
    template = Template(template_path.read_text(encoding="utf-8"))

    summary = db.compute_summary(users)
    normalized_status = active_status if active_status in {"all", "available", "unavailable"} else "all"
    normalized_query = search_query.strip().lower()

    visible_users = []
    for user in users:
        if normalized_status == "available" and not user["is_available"]:
            continue
        if normalized_status == "unavailable" and user["is_available"]:
            continue
        if normalized_query:
            haystack = f"{user['name']} {user['role']} {user['department']}".lower()
            if normalized_query not in haystack:
                continue
        visible_users.append(user)

    if visible_users:
        user_cards_html = "\n".join(render_user_row(u, normalized_status) for u in visible_users)
        empty_state_class = "empty-state is-hidden"
    else:
        user_cards_html = ""
        empty_state_class = "empty-state"

    available_pct = round((summary["available"] / summary["total"]) * 100) if summary["total"] else 0

    return template.safe_substitute(
        total_count=summary["total"],
        available_count=summary["available"],
        unavailable_count=summary["unavailable"],
        available_pct=available_pct,
        search_value=html.escape(search_query),
        filter_all_active="is-active" if normalized_status == "all" else "",
        filter_available_active="is-active" if normalized_status == "available" else "",
        filter_unavailable_active="is-active" if normalized_status == "unavailable" else "",
        active_status=html.escape(normalized_status),
        user_cards_html=user_cards_html,
        empty_state_class=empty_state_class,
        visible_count=len(visible_users),
    )


class AvailabilityRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving the dashboard UI and JSON availability API."""

    def __init__(self, *args: Any, db_path: Path | str = db.DEFAULT_DB_PATH, **kwargs: Any) -> None:
        self.db_path = Path(db_path)
        super().__init__(*args, **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        """Emit concise server logs."""
        print(f"[{self.log_date_time_string()}] {format % args}")

    def _send_bytes(
        self,
        status: HTTPStatus,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status.value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self._send_bytes(
            status,
            body,
            "application/json; charset=utf-8",
            extra_headers={"Cache-Control": "no-store"},
        )

    def _read_json_body(self) -> dict[str, Any] | None:
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if content_length <= 0 or content_length > 65536:
            return None

        raw = self.rfile.read(content_length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            query = parse_qs(parsed.query)
            status_filter = query.get("status", ["all"])[0]
            search_query = query.get("q", [""])[0]
            users = db.list_users(self.db_path)
            rendered = render_dashboard_html(
                users,
                active_status=status_filter,
                search_query=search_query,
            )
            self._send_bytes(
                HTTPStatus.OK,
                rendered.encode("utf-8"),
                "text/html; charset=utf-8",
                extra_headers={"Cache-Control": "no-store"},
            )
            return

        if path == "/api/users":
            users = db.list_users(self.db_path)
            self._send_json(
                HTTPStatus.OK,
                {
                    "users": users,
                    "summary": db.compute_summary(users),
                },
            )
            return

        if path.startswith("/static/"):
            self._serve_static(path[len("/static/"):])
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        match = USER_AVAILABILITY_RE.match(parsed.path)
        if not match:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})
            return

        user_id = int(match.group(1))
        payload = self._read_json_body()
        if payload is None or "is_available" not in payload:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "Request body must be JSON with boolean 'is_available'"},
            )
            return

        is_available = payload["is_available"]
        if not isinstance(is_available, bool):
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "'is_available' must be a strict boolean (true or false)"},
            )
            return

        updated_user = db.update_user_availability(user_id, is_available, db_path=self.db_path)
        if updated_user is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"User {user_id} not found"})
            return

        users = db.list_users(self.db_path)
        self._send_json(
            HTTPStatus.OK,
            {
                "user": updated_user,
                "summary": db.compute_summary(users),
            },
        )

    def do_POST(self) -> None:
        parsed = urlparse(self.path)

        # HTML form fallback for toggling without JavaScript
        form_match = USER_FORM_TOGGLE_RE.match(parsed.path)
        if form_match:
            user_id = int(form_match.group(1))
            db.toggle_user_availability(user_id, db_path=self.db_path)
            query = parse_qs(parsed.query)
            status_filter = query.get("status", ["all"])[0]
            redirect_target = "/" if status_filter not in {"available", "unavailable"} else f"/?status={status_filter}"
            self.send_response(HTTPStatus.SEE_OTHER.value)
            self.send_header("Location", redirect_target)
            self.end_headers()
            return

        if parsed.path == "/api/users":
            payload = self._read_json_body()
            if payload is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
                return

            name = payload.get("name", "")
            role = payload.get("role", "")
            department = payload.get("department", "")
            is_available = payload.get("is_available", True)

            if not isinstance(name, str) or not isinstance(role, str) or not isinstance(department, str):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "'name', 'role', and 'department' must be strings"},
                )
                return
            if not isinstance(is_available, bool):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "'is_available' must be a boolean"},
                )
                return

            existing = db.list_users(self.db_path)
            color = AVATAR_PALETTE[len(existing) % len(AVATAR_PALETTE)]
            try:
                created = db.create_user(
                    name=name,
                    role=role,
                    department=department,
                    is_available=is_available,
                    avatar_color=color,
                    db_path=self.db_path,
                )
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            users = db.list_users(self.db_path)
            self._send_json(
                HTTPStatus.CREATED,
                {
                    "user": created,
                    "summary": db.compute_summary(users),
                },
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

    def _serve_static(self, rel_path: str) -> None:
        if not rel_path or ".." in rel_path:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden"})
            return

        target = (STATIC_DIR / rel_path).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Asset not found"})
            return

        content_type = MIME_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self._send_bytes(
            HTTPStatus.OK,
            target.read_bytes(),
            content_type,
            extra_headers={"Cache-Control": "no-cache"},
        )


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    db_path: Path | str = db.DEFAULT_DB_PATH,
    seed: bool = True,
) -> ThreadingHTTPServer:
    """Initialize the database and construct a configured HTTP server."""
    db.init_db(db_path=db_path, seed=seed)
    handler_cls = partial(AvailabilityRequestHandler, db_path=db_path)
    return ThreadingHTTPServer((host, port), handler_cls)


def main() -> None:
    """Start the Team Availability Tracker web server."""
    host = "127.0.0.1"
    port = 8000
    server = create_server(host=host, port=port)
    print(f"Team Availability Tracker running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
