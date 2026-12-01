# Team Availability Tracker

A Python, SQLite, HTML, and CSS dashboard for tracking team member availability with real-time state synchronization and conditional rendering.

## Features

- **SQLite Boolean Persistence (`db.py`)**: Stores `is_available` (`0`/`1` checked constraint) and `updated_at` timestamps in `team_availability.db`, seeded with 8 sample team members on first run.
- **Server-Side Conditional Rendering (`app.py`, `templates/index.html`)**: Renders initial card states (`is-available` / `is-unavailable`), switch `checked` attributes, `aria-checked`, status badges, summary metrics, and empty states directly from SQLite.
- **Full-Stack State Synchronization (`static/app.js`, `static/styles.css`)**:
  - Toggling a switch sends `PATCH /api/users/<id>/availability` with a strict boolean `is_available` payload.
  - Updates card styling, status badge, summary KPIs, and active filter visibility from the confirmed database response.
  - Automatically rolls back the toggle and displays an error toast if persistence fails.
  - Includes a `Refresh State` action, visibility-change resync, `+ Add Member` form, and `<noscript>` HTML form POST fallback (`POST /users/<id>/toggle`).

## Run Locally

```bash
python app.py
```

Open `http://127.0.0.1:8000` in your browser.

## Run Tests

```bash
python -m unittest discover -s tests -v
```
