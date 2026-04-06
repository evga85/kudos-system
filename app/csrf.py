import secrets

from fastapi import HTTPException, Request, status


CSRF_TOKEN_KEY = "_csrf_token"


def generate_csrf_token(request: Request) -> str:
    token = request.session.get(CSRF_TOKEN_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        request.session[CSRF_TOKEN_KEY] = token
    return token


def validate_csrf_token(request: Request, submitted_token: str) -> None:
    session_token = request.session.get(CSRF_TOKEN_KEY)
    if not session_token or not secrets.compare_digest(session_token, submitted_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token verification failed",
        )
    # Rotate token after successful validation
    request.session[CSRF_TOKEN_KEY] = secrets.token_urlsafe(32)
