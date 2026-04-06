# Kudos System

A small FastAPI + SQLite internal Kudos system built with a specification-first workflow for Datacom Task 2.

## Features

- Demo login with seeded employee and admin users
- Kudos creation for colleague recognition
- Public dashboard feed of recent visible kudos
- Admin moderation to hide, restore, or soft-delete messages
- Validation for self-kudos, empty messages, long messages, invalid receivers, and duplicate submissions
- Responsive server-rendered UI
- Pytest coverage for core workflows

## Setup

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Run the app:

```bash
uvicorn app.main:app --reload
```

Open:

```text
http://127.0.0.1:8000
```

The app seeds these demo users on first database initialization:

- Alice Johnson, employee
- Brian Patel, employee
- Carla Nguyen, employee
- Dana Smith, admin

## Tests

Run:

```bash
python3 -m pytest
```

Optional syntax check:

```bash
python3 -m py_compile app/*.py
```

## Configuration

- `DATABASE_URL`: overrides the default `sqlite:///./kudos.db`
- `SESSION_SECRET`: overrides the local development session signing secret

## GitHub Submission

This project is intentionally isolated in `Task2/kudos-system` so older Task 1 files are not included in the repository. Create a public GitHub repository named `kudos-system`, add it as `origin`, and push the local `main` branch.
