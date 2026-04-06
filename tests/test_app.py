import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import get_session_factory
from app.main import create_app
from app.models import Kudos, User


@pytest.fixture()
def client(tmp_path):
    db_path = tmp_path / "test.db"
    app = create_app(f"sqlite:///{db_path}")
    with TestClient(app) as test_client:
        yield test_client


def _extract_csrf_token(html: str) -> str:
    match = re.search(r'name="_csrf_token"\s+value="([^"]+)"', html)
    assert match, "CSRF token not found in page"
    return match.group(1)


def login(client, user_id=1):
    page = client.get("/login")
    token = _extract_csrf_token(page.text)
    return client.post(
        "/session",
        data={"user_id": user_id, "_csrf_token": token},
        follow_redirects=False,
    )


def logout(client):
    dashboard = client.get("/dashboard")
    token = _extract_csrf_token(dashboard.text)
    return client.post("/logout", data={"_csrf_token": token}, follow_redirects=False)


def _get_csrf_from_dashboard(client) -> str:
    page = client.get("/dashboard")
    return _extract_csrf_token(page.text)


def _get_csrf_from_admin(client) -> str:
    page = client.get("/admin/kudos")
    return _extract_csrf_token(page.text)


def get_db():
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()


def test_seeded_users_load_correctly(client):
    db = next(get_db())
    users = db.query(User).order_by(User.id).all()
    assert len(users) == 4
    assert users[0].name == "Alice Johnson"
    assert users[-1].role == "admin"


def test_login_session_role_behavior(client):
    response = login(client, user_id=1)
    assert response.status_code == 303
    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert "Alice Johnson" in dashboard.text
    assert "Give Kudos" in dashboard.text


def test_employee_can_create_valid_kudos(client):
    login(client, user_id=1)
    token = _get_csrf_from_dashboard(client)
    response = client.post(
        "/kudos",
        data={"receiver_id": 2, "message": "Great teamwork on the rollout.", "_csrf_token": token},
        follow_redirects=False,
    )
    assert response.status_code == 303
    dashboard = client.get("/dashboard")
    assert "Great teamwork on the rollout." in dashboard.text


def test_self_kudos_is_rejected(client):
    login(client, user_id=1)
    token = _get_csrf_from_dashboard(client)
    response = client.post(
        "/kudos",
        data={"receiver_id": 1, "message": "I did a great job.", "_csrf_token": token},
    )
    assert response.status_code == 400
    assert "You cannot give kudos to yourself." in response.text


@pytest.mark.parametrize(
    "message, expected_error",
    [
        ("", "Kudos message is required."),
        ("x" * 501, "Kudos message must be 500 characters or fewer."),
    ],
)
def test_message_validation(client, message, expected_error):
    login(client, user_id=1)
    token = _get_csrf_from_dashboard(client)
    response = client.post(
        "/kudos",
        data={"receiver_id": 2, "message": message, "_csrf_token": token},
    )
    assert response.status_code == 400
    assert expected_error in response.text


def test_duplicate_kudos_spam_rule_is_enforced(client):
    login(client, user_id=1)
    token = _get_csrf_from_dashboard(client)
    payload = {"receiver_id": 2, "message": "Thank you for pairing with me.", "_csrf_token": token}
    first = client.post("/kudos", data=payload, follow_redirects=False)
    # Token was rotated after first POST, get a new one
    token2 = _get_csrf_from_dashboard(client)
    payload2 = {"receiver_id": 2, "message": "Thank you for pairing with me.", "_csrf_token": token2}
    second = client.post("/kudos", data=payload2)
    assert first.status_code == 303
    assert second.status_code == 400
    assert "already submitted recently" in second.text


def test_dashboard_feed_shows_only_visible_non_deleted_kudos(client):
    login(client, user_id=1)
    token = _get_csrf_from_dashboard(client)
    client.post(
        "/kudos",
        data={"receiver_id": 2, "message": "Visible until moderation.", "_csrf_token": token},
        follow_redirects=False,
    )
    logout(client)
    login(client, user_id=4)
    admin_token = _get_csrf_from_admin(client)
    client.post(
        "/admin/kudos/1/hide",
        data={"reason": "Not appropriate for feed", "_csrf_token": admin_token},
        follow_redirects=False,
    )
    dashboard = client.get("/dashboard")
    assert "Visible until moderation." not in dashboard.text


def test_feed_pagination_returns_bounded_recent_kudos(client):
    login(client, user_id=1)
    for index in range(12):
        token = _get_csrf_from_dashboard(client)
        client.post(
            "/kudos",
            data={"receiver_id": 2, "message": f"Pagination message {index:02d}", "_csrf_token": token},
            follow_redirects=False,
        )

    first_page = client.get("/dashboard?page=1")
    second_page = client.get("/dashboard?page=2")
    assert first_page.status_code == 200
    assert second_page.status_code == 200
    assert "Pagination message 11" in first_page.text
    assert "Pagination message 00" not in first_page.text
    assert "Pagination message 00" in second_page.text


def test_admin_can_hide_unhide_and_soft_delete_kudos(client):
    login(client, user_id=1)
    token = _get_csrf_from_dashboard(client)
    client.post(
        "/kudos",
        data={"receiver_id": 2, "message": "Needs review.", "_csrf_token": token},
        follow_redirects=False,
    )
    logout(client)
    login(client, user_id=4)

    admin_token = _get_csrf_from_admin(client)
    hide = client.post(
        "/admin/kudos/1/hide",
        data={"reason": "Spam", "_csrf_token": admin_token},
        follow_redirects=False,
    )
    assert hide.status_code == 303
    db = next(get_db())
    kudos = db.get(Kudos, 1)
    assert kudos.is_visible is False
    assert kudos.reason_for_moderation == "Spam"

    admin_token = _get_csrf_from_admin(client)
    unhide = client.post(
        "/admin/kudos/1/unhide",
        data={"_csrf_token": admin_token},
        follow_redirects=False,
    )
    assert unhide.status_code == 303
    db.refresh(kudos)
    assert kudos.is_visible is True

    admin_token = _get_csrf_from_admin(client)
    delete = client.post(
        "/admin/kudos/1/delete",
        data={"reason": "Duplicate", "_csrf_token": admin_token},
        follow_redirects=False,
    )
    assert delete.status_code == 303
    db.refresh(kudos)
    assert kudos.is_deleted is True
    assert kudos.is_visible is False


def test_non_admin_cannot_access_moderation_actions(client):
    login(client, user_id=1)
    token = _get_csrf_from_dashboard(client)
    response = client.post("/admin/kudos/1/hide", data={"reason": "No", "_csrf_token": token})
    assert response.status_code == 403


def test_csrf_token_required_on_post(client):
    login(client, user_id=1)
    response = client.post(
        "/kudos",
        data={"receiver_id": 2, "message": "No CSRF token"},
    )
    assert response.status_code == 422


def test_generated_pages_return_successful_responses(client):
    login_page = client.get("/login")
    assert login_page.status_code == 200

    login(client, user_id=1)
    assert client.get("/dashboard").status_code == 200

    logout(client)
    login(client, user_id=4)
    assert client.get("/admin/kudos").status_code == 200


def test_admin_moderation_page_is_paginated(client):
    login(client, user_id=1)
    for i in range(22):
        token = _get_csrf_from_dashboard(client)
        client.post(
            "/kudos",
            data={"receiver_id": 2, "message": f"Admin page msg {i:02d}", "_csrf_token": token},
            follow_redirects=False,
        )
    logout(client)
    login(client, user_id=4)

    page1 = client.get("/admin/kudos?page=1")
    page2 = client.get("/admin/kudos?page=2")
    assert page1.status_code == 200
    assert page2.status_code == 200
    assert "Page 1 of 2" in page1.text
    assert "Page 2 of 2" in page2.text


def test_documentation_includes_run_and_test_instructions():
    root = Path(__file__).resolve().parents[1]
    specification = (root / "SPECIFICATION.md").read_text()
    readme = (root / "README.md").read_text()
    assert "python3 -m pytest" in specification
    assert "uvicorn app.main:app --reload" in readme
