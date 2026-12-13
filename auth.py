import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

import models
from database import get_db

SESSION_COOKIE_NAME = "sourcemate_session"
SESSION_TTL_DAYS = 7
DEFAULT_RESET_TOKEN_TTL_MINUTES = 30
DEFAULT_VERIFICATION_TOKEN_TTL_MINUTES = 60


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("Password must be 72 bytes or fewer.")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Check a plaintext password against a stored bcrypt hash."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        return False
    return bcrypt.checkpw(password_bytes, password_hash.encode("utf-8"))


def hash_token(raw_token: str) -> str:
    """Hash a raw token with SHA-256 before storing or looking it up in PostgreSQL."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def hash_session_token(raw_token: str) -> str:
    """Hash a raw session token before storing or looking it up in PostgreSQL."""
    return hash_token(raw_token)


def _read_ttl_minutes(env_var: str, default_minutes: int) -> int:
    """Parse a positive TTL in minutes from env, bounded cleanly between 5 and 1440."""
    raw_value = os.getenv(env_var, "").strip()
    if not raw_value:
        return default_minutes
    try:
        minutes = int(raw_value)
        return max(5, min(minutes, 1440))
    except ValueError:
        return default_minutes


def get_reset_token_ttl_minutes() -> int:
    """Return password reset token lifetime in minutes from env (default 30)."""
    return _read_ttl_minutes("RESET_TOKEN_TTL_MINUTES", DEFAULT_RESET_TOKEN_TTL_MINUTES)


def get_verification_token_ttl_minutes() -> int:
    """Return email verification token lifetime in minutes from env (default 60)."""
    return _read_ttl_minutes(
        "EMAIL_VERIFICATION_TTL_MINUTES", DEFAULT_VERIFICATION_TOKEN_TTL_MINUTES
    )


def _issue_single_use_token(
    model_cls, user_id: int, ttl_minutes: int, db: Session
) -> tuple[str, int]:
    """Invalidate older unused tokens for user_id and persist a new SHA-256 token hash."""
    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)

    (
        db.query(model_cls)
        .filter(
            model_cls.user_id == user_id,
            model_cls.used_at.is_(None),
        )
        .delete(synchronize_session=False)
    )

    row = model_cls(
        user_id=user_id,
        token_hash=hash_token(raw_token),
        expires_at=expires_at,
    )
    db.add(row)
    db.commit()
    return raw_token, ttl_minutes


def _find_valid_single_use_token(model_cls, raw_token: str, db: Session):
    """Return the active, unused, unexpired token row for model_cls or None."""
    cleaned = raw_token.strip()
    if not cleaned:
        return None
    token_hash = hash_token(cleaned)
    row = (
        db.query(model_cls)
        .filter(model_cls.token_hash == token_hash)
        .first()
    )
    if not row or row.used_at is not None:
        return None

    now = datetime.now(timezone.utc)
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        return None
    return row


def create_password_reset_token(user_id: int, db: Session) -> tuple[str, int]:
    """Invalidate older unused reset tokens for user_id and issue a new single-use token."""
    return _issue_single_use_token(
        models.PasswordResetToken, user_id, get_reset_token_ttl_minutes(), db
    )


def find_valid_reset_token(raw_token: str, db: Session) -> models.PasswordResetToken | None:
    """Return the active, unused, unexpired PasswordResetToken row or None."""
    return _find_valid_single_use_token(models.PasswordResetToken, raw_token, db)


def create_verification_token(user_id: int, db: Session) -> tuple[str, int]:
    """Invalidate older unused verification tokens and issue a new single-use token."""
    return _issue_single_use_token(
        models.EmailVerificationToken,
        user_id,
        get_verification_token_ttl_minutes(),
        db,
    )


def find_valid_verification_token(
    raw_token: str, db: Session
) -> models.EmailVerificationToken | None:
    """Return the active, unused, unexpired EmailVerificationToken row or None."""
    return _find_valid_single_use_token(models.EmailVerificationToken, raw_token, db)


def create_user_session(user_id: int, db: Session) -> tuple[str, datetime]:
    """Create and persist a new server-side session token for a user."""
    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)
    session_row = models.UserSession(
        user_id=user_id,
        token_hash=hash_session_token(raw_token),
        expires_at=expires_at,
    )
    db.add(session_row)
    db.commit()
    return raw_token, expires_at


def extract_session_token(request: Request) -> str | None:
    """Read session token from Authorization Bearer header or HttpOnly cookie."""
    auth_header = request.headers.get("Authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> models.User:
    """Authenticate the current request or raise 401 Unauthorized."""
    raw_token = extract_session_token(request)
    if not raw_token:
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please log in.",
        )

    token_hash = hash_session_token(raw_token)
    session_row = (
        db.query(models.UserSession)
        .filter(models.UserSession.token_hash == token_hash)
        .first()
    )
    if not session_row:
        raise HTTPException(
            status_code=401,
            detail="Invalid or logged-out session. Please log in again.",
        )

    now = datetime.now(timezone.utc)
    expires_at = session_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        db.delete(session_row)
        db.commit()
        raise HTTPException(
            status_code=401,
            detail="Session expired. Please log in again.",
        )

    user = db.query(models.User).filter(models.User.id == session_row.user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User account not found.")
    return user


def revoke_session_token(request: Request, db: Session) -> None:
    """Delete the active session row if a valid token is present."""
    raw_token = extract_session_token(request)
    if not raw_token:
        return
    token_hash = hash_session_token(raw_token)
    (
        db.query(models.UserSession)
        .filter(models.UserSession.token_hash == token_hash)
        .delete()
    )
    db.commit()
