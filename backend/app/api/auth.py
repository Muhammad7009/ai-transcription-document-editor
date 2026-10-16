"""
Authentication HTTP endpoints.

Cookie strategy:
  - Refresh token: httpOnly cookie, Path=/auth, SameSite=Lax
  - Access token: JSON response body only; the client keeps it in memory

Refresh rotation: on /auth/refresh, the presented token is revoked and
a new one issued. Reuse of an old (revoked) token is not specially
handled in this batch — a later phase may add reuse detection.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.jwt import create_access_token
from app.db.session import get_db
from app.models import User
from app.schemas.auth import TokenResponse, UserCreate, UserLogin, UserPublic
from app.services import (
    AuthService,
    EmailAlreadyRegistered,
    InvalidCredentials,
    InvalidRefreshToken,
)

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE_NAME = "refresh_token"
REFRESH_COOKIE_PATH = "/auth"


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        max_age=settings.refresh_token_expire_days * 24 * 3600,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=(settings.app_env == "production"),
        samesite="lax",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=False,
        samesite="lax",
    )


def _token_response(user: User) -> TokenResponse:
    settings = get_settings()
    access = create_access_token(user.id)
    return TokenResponse(
        access_token=access,
        token_type="bearer",
        expires_in=settings.access_token_expire_minutes * 60,
    )


# ----------------------------------------------------------------------
# Register
# ----------------------------------------------------------------------

@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: UserCreate,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    svc = AuthService(db)

    try:
        user = svc.register(payload.email, payload.password)
    except EmailAlreadyRegistered as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        ) from exc

    raw_refresh = svc.issue_refresh_token(
        user,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    _set_refresh_cookie(response, raw_refresh)
    return _token_response(user)


# ----------------------------------------------------------------------
# Login
# ----------------------------------------------------------------------

@router.post("/login", response_model=TokenResponse)
def login(
    payload: UserLogin,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    svc = AuthService(db)

    try:
        user = svc.authenticate(payload.email, payload.password)
    except InvalidCredentials as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        ) from exc

    raw_refresh = svc.issue_refresh_token(
        user,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    _set_refresh_cookie(response, raw_refresh)
    return _token_response(user)


# ----------------------------------------------------------------------
# Refresh
# ----------------------------------------------------------------------

@router.post("/refresh", response_model=TokenResponse)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token",
        )

    svc = AuthService(db)
    try:
        user = svc.consume_refresh_token(raw_refresh)
    except InvalidRefreshToken as exc:
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        ) from exc

    # Rotation: revoke old, issue new.
    svc.revoke_refresh_token(raw_refresh)
    new_raw = svc.issue_refresh_token(
        user,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    _set_refresh_cookie(response, new_raw)
    return _token_response(user)


# ----------------------------------------------------------------------
# Logout
# ----------------------------------------------------------------------

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Response:
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_refresh:
        AuthService(db).revoke_refresh_token(raw_refresh)

    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


# ----------------------------------------------------------------------
# Me (protected)
# ----------------------------------------------------------------------

@router.get("/me", response_model=UserPublic)
def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user