import secrets

from fastapi import HTTPException, Request, status

CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"
CSRF_MAX_AGE = 60 * 60 * 2


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def get_csrf_token(request: Request) -> str:
    token = getattr(request.state, "csrf_token", None)

    if not token:
        token = request.cookies.get(CSRF_COOKIE_NAME) or generate_csrf_token()
        request.state.csrf_token = token

    return token


def validate_csrf(request: Request, submitted_token: str | None = None) -> None:
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    request_token = submitted_token or request.headers.get(CSRF_HEADER_NAME)

    if (
        not cookie_token
        or not request_token
        or not secrets.compare_digest(cookie_token, request_token)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token. Refresh the page and try again.",
        )


def require_csrf(request: Request) -> None:
    """Dependency that validates the CSRF header for fetch/JSON routes."""

    validate_csrf(request)
