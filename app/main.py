import math
import os
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from app.csrf import generate_csrf_token, validate_csrf_token
from app.database import configure_database, get_db, init_db
from app.models import User
from app.services import (
    count_all_kudos,
    count_visible_kudos,
    create_kudos,
    delete_kudos,
    get_active_user,
    get_recent_kudos,
    hide_kudos,
    list_active_users,
    list_all_kudos_for_admin,
    list_colleagues,
    unhide_kudos,
)

_APP_DIR = Path(__file__).resolve().parent
_TEMPLATES_DIR = str(_APP_DIR / "templates")
_STATIC_DIR = str(_APP_DIR / "static")

FEED_PAGE_SIZE = 10
ADMIN_PAGE_SIZE = 20

templates = Jinja2Templates(directory=_TEMPLATES_DIR)


def _redirect(path: str) -> RedirectResponse:
    return RedirectResponse(path, status_code=status.HTTP_303_SEE_OTHER)


def get_current_user(request: Request, db: Session) -> Optional[User]:
    user_id = request.session.get("user_id")
    if user_id is None:
        return None
    return get_active_user(db, int(user_id))


def require_user(request: Request, db: Session) -> User:
    user = get_current_user(request, db)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    return user


def require_admin(request: Request, db: Session) -> User:
    user = require_user(request, db)
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)
    return user


def _dashboard_context(
    request: Request,
    db: Session,
    current_user: User,
    page: int = 1,
    error: Optional[str] = None,
    success: Optional[str] = None,
    selected_receiver_id: Optional[int] = None,
    draft_message: str = "",
) -> dict:
    safe_page = max(page, 1)
    offset = (safe_page - 1) * FEED_PAGE_SIZE
    total_kudos = count_visible_kudos(db)
    total_pages = max(math.ceil(total_kudos / FEED_PAGE_SIZE), 1)
    return {
        "request": request,
        "current_user": current_user,
        "colleagues": list_colleagues(db, current_user),
        "kudos_feed": get_recent_kudos(db, limit=FEED_PAGE_SIZE, offset=offset),
        "page": safe_page,
        "total_pages": total_pages,
        "error": error,
        "success": success,
        "selected_receiver_id": selected_receiver_id,
        "draft_message": draft_message,
        "csrf_token": generate_csrf_token(request),
    }


def create_app(database_url: Optional[str] = None) -> FastAPI:
    if database_url:
        configure_database(database_url)

    init_db(seed=True)

    app = FastAPI(title="Kudos System")
    app.add_middleware(
        SessionMiddleware,
        secret_key=os.getenv("SESSION_SECRET", "local-development-session-secret"),
        same_site="lax",
        https_only=False,
    )
    app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def home(request: Request) -> RedirectResponse:
        if request.session.get("user_id"):
            return _redirect("/dashboard")
        return _redirect("/login")

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
        if request.session.get("user_id"):
            return _redirect("/dashboard")
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "users": list_active_users(db),
                "csrf_token": generate_csrf_token(request),
            },
        )

    @app.post("/session")
    def create_session(
        request: Request,
        user_id: int = Form(...),
        csrf_token: str = Form(..., alias="_csrf_token"),
        db: Session = Depends(get_db),
    ) -> RedirectResponse:
        validate_csrf_token(request, csrf_token)
        user = get_active_user(db, user_id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST)
        request.session["user_id"] = user.id
        return _redirect("/dashboard")

    @app.post("/logout")
    def logout(
        request: Request,
        csrf_token: str = Form(..., alias="_csrf_token"),
    ) -> RedirectResponse:
        validate_csrf_token(request, csrf_token)
        request.session.clear()
        return _redirect("/login")

    @app.get("/dashboard", response_class=HTMLResponse)
    def dashboard(
        request: Request,
        page: int = 1,
        db: Session = Depends(get_db),
    ) -> HTMLResponse:
        current_user = get_current_user(request, db)
        if current_user is None:
            return _redirect("/login")
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            _dashboard_context(
                request=request,
                db=db,
                current_user=current_user,
                page=page,
                success=request.query_params.get("success"),
            ),
        )

    @app.post("/kudos", response_class=HTMLResponse)
    def submit_kudos(
        request: Request,
        receiver_id: int = Form(...),
        message: str = Form(""),
        csrf_token: str = Form(..., alias="_csrf_token"),
        db: Session = Depends(get_db),
    ) -> HTMLResponse:
        current_user = get_current_user(request, db)
        if current_user is None:
            return _redirect("/login")
        validate_csrf_token(request, csrf_token)
        try:
            create_kudos(db, current_user, receiver_id, message)
        except ValueError as exc:
            return templates.TemplateResponse(
                request,
                "dashboard.html",
                _dashboard_context(
                    request=request,
                    db=db,
                    current_user=current_user,
                    error=str(exc),
                    selected_receiver_id=receiver_id,
                    draft_message=message,
                ),
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return _redirect("/dashboard?success=Kudos%20submitted")

    @app.get("/admin/kudos", response_class=HTMLResponse)
    def admin_kudos(
        request: Request,
        page: int = 1,
        db: Session = Depends(get_db),
    ) -> HTMLResponse:
        current_user = require_admin(request, db)
        safe_page = max(page, 1)
        offset = (safe_page - 1) * ADMIN_PAGE_SIZE
        total = count_all_kudos(db)
        total_pages = max(math.ceil(total / ADMIN_PAGE_SIZE), 1)
        return templates.TemplateResponse(
            request,
            "admin_kudos.html",
            {
                "current_user": current_user,
                "kudos_items": list_all_kudos_for_admin(db, limit=ADMIN_PAGE_SIZE, offset=offset),
                "page": safe_page,
                "total_pages": total_pages,
                "csrf_token": generate_csrf_token(request),
            },
        )

    @app.post("/admin/kudos/{kudos_id}/hide")
    def admin_hide_kudos(
        request: Request,
        kudos_id: int,
        reason: str = Form(""),
        csrf_token: str = Form(..., alias="_csrf_token"),
        db: Session = Depends(get_db),
    ) -> RedirectResponse:
        current_user = require_admin(request, db)
        validate_csrf_token(request, csrf_token)
        hide_kudos(db, kudos_id, current_user, reason)
        return _redirect("/admin/kudos")

    @app.post("/admin/kudos/{kudos_id}/unhide")
    def admin_unhide_kudos(
        request: Request,
        kudos_id: int,
        csrf_token: str = Form(..., alias="_csrf_token"),
        db: Session = Depends(get_db),
    ) -> RedirectResponse:
        current_user = require_admin(request, db)
        validate_csrf_token(request, csrf_token)
        unhide_kudos(db, kudos_id, current_user)
        return _redirect("/admin/kudos")

    @app.post("/admin/kudos/{kudos_id}/delete")
    def admin_delete_kudos(
        request: Request,
        kudos_id: int,
        reason: str = Form(""),
        csrf_token: str = Form(..., alias="_csrf_token"),
        db: Session = Depends(get_db),
    ) -> RedirectResponse:
        current_user = require_admin(request, db)
        validate_csrf_token(request, csrf_token)
        delete_kudos(db, kudos_id, current_user, reason)
        return _redirect("/admin/kudos")

    return app


app = create_app()
