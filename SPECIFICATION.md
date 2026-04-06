# Kudos System Specification

**Repository:** https://github.com/evga85/kudos-system

## 1. Overview

The Kudos System is an internal web application that enables employees to publicly recognise colleagues with short messages of appreciation. Administrators can moderate content to keep the public feed appropriate. The system is designed as a lightweight, server-rendered application suitable for deployment on an internal network.

---

## 2. Functional Requirements

### 2.1 User Stories

#### US-1: Demo Authentication

> As an employee, I can sign in with a seeded demo profile so I can use the internal Kudos workflow without external identity setup.

**Acceptance Criteria:**

- The login page displays all active users in a dropdown selector, showing name and role.
- Selecting a user and submitting the form stores the user ID in a server-side signed session cookie.
- Authenticated users who visit `/login` are redirected to the dashboard.
- Unauthenticated users who visit any protected page are redirected to `/login`.
- Users can log out, which clears the session and redirects to `/login`.

#### US-2: Colleague Selection

> As an employee, I can select an active colleague from a list so I can direct kudos to the right person.

**Acceptance Criteria:**

- The kudos form displays a dropdown of all active users excluding the current user.
- Inactive users never appear in the colleague selector.
- The list is sorted alphabetically by name.

#### US-3: Kudos Message Creation

> As an employee, I can write a 1-500 character appreciation message and submit it.

**Acceptance Criteria:**

- The message field is required; empty or whitespace-only messages are rejected with a clear error.
- Messages exceeding 500 characters are rejected with a clear error.
- Leading and trailing whitespace is trimmed before validation and storage.
- A user cannot give kudos to themselves; attempting to do so returns a validation error.
- Duplicate submissions (same giver, receiver, and message text) within a 10-minute window are rejected.
- On successful submission the user is redirected to the dashboard with a success notification.
- On validation failure the form is re-rendered with the error message, preserving the selected receiver and draft message.

#### US-4: Public Kudos Feed

> As an employee, I can view a dashboard feed of recent kudos on the main page.

**Acceptance Criteria:**

- The feed displays only kudos where `is_visible = true` AND `is_deleted = false`.
- Kudos are ordered newest-first by `created_at`, with `id` as a tiebreaker.
- The feed is paginated with 10 items per page.
- Pagination controls display "Previous" and "Next" links and a "Page X of Y" indicator.
- Each kudos card shows the message, giver name, receiver name, and formatted timestamp.
- When no kudos exist, an empty-state message is displayed.

#### US-5: Content Moderation — Hide and Restore

> As an administrator, I can hide or restore inappropriate kudos messages.

**Acceptance Criteria:**

- Only users with the `admin` role can access the moderation page and actions.
- Non-admin users receive HTTP 403 Forbidden when attempting moderation actions.
- Hiding a kudos sets `is_visible = false` and records `moderated_by`, `moderated_at`, and `reason_for_moderation`.
- Unhiding restores `is_visible = true` for non-deleted kudos and records updated moderation metadata.
- Deleted kudos cannot be restored via unhide.

#### US-6: Content Moderation — Soft Delete with Reason

> As an administrator, I can soft-delete kudos and record a moderation reason so later reviewers understand why the action was taken.

**Acceptance Criteria:**

- Soft-deleting a kudos sets `is_deleted = true` and `is_visible = false`.
- The moderation reason, moderator identity, and timestamp are recorded.
- If no reason is provided, a default reason ("Deleted by administrator." / "Hidden by administrator.") is stored.
- The moderation page displays all kudos (including hidden and deleted) with their current status and moderation notes.
- The moderation page is paginated with 20 items per page.

### 2.2 Edge Cases and Spam Prevention

| Scenario | Handling |
|---|---|
| Self-kudos | Rejected with validation error |
| Inactive or non-existent receiver | Rejected with validation error |
| Empty or whitespace-only message | Rejected with validation error |
| Message exceeding 500 characters | Rejected with validation error |
| Duplicate submission within 10 minutes | Rejected with spam-prevention error |
| Non-admin accessing moderation | HTTP 403 Forbidden |
| Moderation of non-existent kudos | Rejected with "not found" error |
| Unauthenticated access to protected routes | Redirect to login |

---

## 3. Non-Functional Requirements

### 3.1 Responsiveness

- All pages must be usable on viewports from 320px (mobile) to 1440px+ (desktop).
- The dashboard switches from a two-column grid to a single-column stack below 760px.
- Buttons expand to full-width on mobile for touch accessibility.

### 3.2 Accessibility

- All form controls have associated `<label>` elements.
- Pagination navigation uses `<nav>` with `aria-label`.
- Semantic HTML elements (`<header>`, `<main>`, `<article>`, `<nav>`, `<section>`) are used throughout.
- Colour contrast ratios meet WCAG 2.1 AA minimum (4.5:1 for body text).

### 3.3 Performance

- Feed queries filter on indexed boolean columns (`is_visible`, `is_deleted`) and apply `LIMIT`/`OFFSET` at the database layer.
- Eager loading (`joinedload`) is used for giver/receiver relationships to avoid N+1 queries.
- Admin moderation view is paginated to prevent unbounded result sets.

---

## 4. Technical Design

### 4.1 Stack

| Component | Technology | Rationale |
|---|---|---|
| Language | Python 3.11+ | Current LTS; avoids deprecated APIs (e.g. `datetime.utcnow`) |
| Web framework | FastAPI | Async-capable, built-in validation, OpenAPI docs |
| Templating | Jinja2 | Server-rendered HTML; auto-escapes output by default |
| Database | SQLite | Zero-config local persistence; suitable for demo/assignment |
| ORM | SQLAlchemy 2.x | Declarative models, relationship loading, migration-ready |
| CSRF protection | Custom session-based tokens | Hidden form fields validated on all POST requests |
| Testing | pytest + FastAPI TestClient | Fast, fixture-based integration tests |

### 4.2 Database Schema

#### `users` Table

| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | INTEGER | PK, auto-increment | |
| `name` | VARCHAR(120) | NOT NULL | Display name |
| `email` | VARCHAR(255) | NOT NULL, UNIQUE, INDEXED | Login identifier |
| `role` | VARCHAR(20) | NOT NULL, DEFAULT `'employee'` | `employee` or `admin` |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT `true` | Soft-disable without deletion |

#### `kudos` Table

| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | INTEGER | PK, auto-increment | |
| `giver_id` | INTEGER | NOT NULL, FK → `users.id`, INDEXED | Who sent the kudos |
| `receiver_id` | INTEGER | NOT NULL, FK → `users.id`, INDEXED | Who received the kudos |
| `message` | TEXT | NOT NULL, 1-500 chars (app-enforced) | Appreciation message |
| `created_at` | DATETIME | NOT NULL, DEFAULT `now(UTC)`, INDEXED | Submission timestamp |
| `is_visible` | BOOLEAN | NOT NULL, DEFAULT `true`, INDEXED | Hidden by moderation? |
| `is_deleted` | BOOLEAN | NOT NULL, DEFAULT `false`, INDEXED | Soft-deleted by moderation? |
| `moderated_by` | INTEGER | NULLABLE, FK → `users.id` | Admin who last moderated |
| `moderated_at` | DATETIME | NULLABLE | Timestamp of last moderation action |
| `reason_for_moderation` | TEXT | NULLABLE | Admin-supplied reason |

#### Relationships

- `users.id` → `kudos.giver_id` (one-to-many: a user gives many kudos)
- `users.id` → `kudos.receiver_id` (one-to-many: a user receives many kudos)
- `users.id` → `kudos.moderated_by` (one-to-many: an admin moderates many kudos)

### 4.3 API Endpoints

#### Authentication

| Method | Path | Auth | Request | Success Response | Error Responses |
|---|---|---|---|---|---|
| GET | `/` | None | — | 303 → `/dashboard` (authed) or `/login` (unauthed) | — |
| GET | `/login` | None | — | 200 HTML login page | 303 → `/dashboard` if already authed |
| POST | `/session` | None | Form: `user_id: int` | 303 → `/dashboard`; sets session cookie | 400 if user not found or inactive |
| POST | `/logout` | Session | — | 303 → `/login`; clears session | — |

#### Kudos

| Method | Path | Auth | Request | Success Response | Error Responses |
|---|---|---|---|---|---|
| GET | `/dashboard` | Session | Query: `page: int = 1` | 200 HTML with form + paginated feed | 303 → `/login` if unauthed |
| POST | `/kudos` | Session | Form: `receiver_id: int`, `message: str` | 303 → `/dashboard?success=...` | 400 HTML with validation error; 303 → `/login` if unauthed |

#### Moderation (Admin Only)

| Method | Path | Auth | Request | Success Response | Error Responses |
|---|---|---|---|---|---|
| GET | `/admin/kudos` | Admin | Query: `page: int = 1` | 200 HTML moderation list | 401 unauthed; 403 non-admin |
| POST | `/admin/kudos/{id}/hide` | Admin | Form: `reason: str = ""` | 303 → `/admin/kudos` | 401 / 403 |
| POST | `/admin/kudos/{id}/unhide` | Admin | — | 303 → `/admin/kudos` | 401 / 403 |
| POST | `/admin/kudos/{id}/delete` | Admin | Form: `reason: str = ""` | 303 → `/admin/kudos` | 401 / 403 |

### 4.4 Frontend Components

```
base.html (shared layout)
├── <header> Site header
│   ├── Brand link → /dashboard
│   └── <nav> (authenticated only)
│       ├── User name + role display
│       ├── Dashboard link
│       ├── Moderation link (admin only)
│       └── Logout form/button
├── <main> Page content slot
│
├── login.html
│   └── .panel.narrow
│       ├── <h1> Page title
│       ├── <p> Instructions
│       └── <form> Demo user selector + submit button
│
├── dashboard.html
│   └── .grid (2-column → 1-column on mobile)
│       ├── .panel (left/top)
│       │   ├── <h1> "Give Kudos"
│       │   ├── .alert.error (conditional)
│       │   ├── .alert.success (conditional)
│       │   └── <form>
│       │       ├── <select> Colleague dropdown (excludes self)
│       │       ├── <textarea> Message (maxlength=500)
│       │       ├── .hint Validation guidance
│       │       └── <button> Submit
│       └── .panel (right/bottom)
│           ├── <h2> "Recent Kudos"
│           ├── .feed
│           │   └── .kudos-card (repeated)
│           │       ├── .message (bold text)
│           │       └── .meta (giver → receiver, timestamp)
│           ├── <nav.pagination> Previous / Page X of Y / Next
│           └── <p> Empty state (when no kudos)
│
└── admin_kudos.html
    └── .panel.wide
        ├── <h1> "Moderate Kudos"
        ├── .admin-list
        │   └── .admin-card (repeated)
        │       ├── .message + .meta (status flags, moderation note)
        │       └── .actions
        │           ├── Hide form (reason input + button)
        │           ├── Unhide button
        │           └── Delete form (reason input + danger button)
        ├── <nav.pagination> (paginated, 20 per page)
        └── <p> Empty state
```

#### Interaction Flow

1. **Login** → POST `/session` → session cookie set → redirect to Dashboard.
2. **Submit Kudos** → POST `/kudos` → validation → success redirect with flash message OR re-render form with error + preserved input.
3. **Moderate** → POST `/admin/kudos/{id}/{action}` → update database → redirect back to moderation list.
4. **Pagination** → GET with `?page=N` → server renders the requested page of results.

### 4.5 Security Considerations

| Concern | Mitigation |
|---|---|
| **Cross-Site Request Forgery (CSRF)** | Session-based CSRF tokens injected as hidden form fields; validated and rotated on every POST |
| **Cross-Site Scripting (XSS)** | Jinja2 auto-escapes all template variables by default |
| **Session integrity** | Signed session cookies via Starlette `SessionMiddleware`; `SESSION_SECRET` must be set in production |
| **Authorization** | Admin-only routes enforce role check; returns 403 for non-admin users |
| **Input validation** | Server-side validation for message length, self-kudos, inactive receivers, and duplicates |
| **SQL injection** | SQLAlchemy ORM parameterises all queries |
| **Session configuration** | `SameSite=Lax`; `HttpOnly` by default via Starlette |

### 4.6 Error Handling and Logging

| Layer | Strategy |
|---|---|
| **User input errors** | Rendered inline on the dashboard form as `.alert.error` messages |
| **Authorization errors** | HTTP 401 (unauthenticated) or 403 (forbidden) responses |
| **Not-found errors** | `ValueError` raised in service layer, caught by route handlers |
| **Request logging** | Uvicorn access logs for all HTTP requests |
| **Audit trail** | Moderation actions are recorded in the `kudos` table (`moderated_by`, `moderated_at`, `reason_for_moderation`) |
| **Production recommendation** | Add structured JSON logging with correlation IDs for moderation audit events |

---

## 5. Implementation Plan

### Phase 1: Data Layer (no dependencies)

| Task | Description | Output |
|---|---|---|
| 1.1 | Create `app/database.py` — SQLAlchemy engine, session factory, `init_db()` | Database module |
| 1.2 | Create `app/models.py` — `User` and `Kudos` ORM models with relationships | Model definitions |
| 1.3 | Seed demo users (3 employees + 1 admin) on first initialisation | Populated `users` table |

### Phase 2: Service Layer (depends on Phase 1)

| Task | Description | Output |
|---|---|---|
| 2.1 | Implement `create_kudos()` with validation (empty, length, self-kudos, inactive receiver, duplicate) | Kudos creation logic |
| 2.2 | Implement `get_recent_kudos()` with visibility filtering, ordering, and pagination | Feed query |
| 2.3 | Implement `count_visible_kudos()` for pagination metadata | Count query |
| 2.4 | Implement `hide_kudos()`, `unhide_kudos()`, `delete_kudos()` with moderation metadata | Moderation logic |
| 2.5 | Implement `list_all_kudos_for_admin()` with pagination | Admin query |

### Phase 3: Routes and Templates (depends on Phase 2)

| Task | Description | Output |
|---|---|---|
| 3.1 | Create `app/main.py` — FastAPI app factory with session and CSRF middleware | Application entry point |
| 3.2 | Implement auth routes: `/login`, `/session`, `/logout`, `/` redirect | Authentication flow |
| 3.3 | Implement `/dashboard` GET and `/kudos` POST with form re-rendering on error | Kudos workflow |
| 3.4 | Implement `/admin/kudos` GET and moderation POST routes with admin guard | Moderation workflow |
| 3.5 | Create Jinja2 templates: `base.html`, `login.html`, `dashboard.html`, `admin_kudos.html` | Server-rendered UI |

### Phase 4: Styling (depends on Phase 3)

| Task | Description | Output |
|---|---|---|
| 4.1 | Create `app/static/styles.css` — responsive layout, component styles, mobile breakpoint | Styled application |

### Phase 5: Testing (depends on Phases 1-4)

| Task | Description | Output |
|---|---|---|
| 5.1 | Test seed data integrity | Verify 4 users, correct roles |
| 5.2 | Test authentication flow (login, session, redirect, logout) | Auth coverage |
| 5.3 | Test kudos creation — valid submission and all validation rules | Validation coverage |
| 5.4 | Test duplicate/spam rejection | Spam rule coverage |
| 5.5 | Test feed visibility filtering (hidden/deleted kudos excluded) | Feed correctness |
| 5.6 | Test feed pagination (>10 items, page boundaries) | Pagination coverage |
| 5.7 | Test admin moderation (hide, unhide, soft-delete, reason recording) | Moderation coverage |
| 5.8 | Test authorization (non-admin receives 403) | Security coverage |
| 5.9 | Test all pages return successful HTTP responses | Smoke tests |

### Phase 6: Documentation (depends on Phases 1-5)

| Task | Description | Output |
|---|---|---|
| 6.1 | Write `README.md` with setup, run, and test instructions | Developer guide |
| 6.2 | Finalise `SPECIFICATION.md` | This document |

### Verification

```bash
# Run all tests
python3 -m pytest -v

# Syntax check
python3 -m py_compile app/main.py
python3 -m py_compile app/models.py
python3 -m py_compile app/services.py
python3 -m py_compile app/database.py

# Start the application
uvicorn app.main:app --reload
```

---

## 6. Deployment Notes

| Setting | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./kudos.db` | Override to use a different database |
| `SESSION_SECRET` | `local-development-session-secret` | **Must** be set to a strong random value in production |

- Local development: `uvicorn app.main:app --reload`
- Tests: `python3 -m pytest`
- The SQLite database file is created automatically on first run.
