import logging
import os
import re
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from time import perf_counter
from typing import Literal
from urllib.parse import quote
from uuid import uuid4

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

import models
from auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_DAYS,
    create_password_reset_token,
    create_user_session,
    create_verification_token,
    find_valid_reset_token,
    get_current_user,
    hash_password,
    hash_token,
    revoke_session_token,
    verify_password,
)
from database import Base, SessionLocal, engine, get_db
from email_utils import (
    EmailConfigurationError,
    EmailDeliveryError,
    load_email_settings,
    send_password_reset_email,
    send_verification_email,
)
from language_utils import (
    detect_question_language,
    looks_like_followup,
    resolve_response_language,
)
from llm import (
    LLMConfigurationError,
    LLMUnavailableError,
    generate_grounded_answer,
    generate_pdf_summary,
    generate_suggested_questions,
    prepare_search_queries,
    warm_up_llm_client,
)
from vector_store import (
    delete_document_chunks,
    delete_document_from_chroma,
    needs_reindex,
    reset_chroma_collection,
    search_document_chunks_timed,
    store_document_chunks,
    warm_up_vector_store,
)

logger = logging.getLogger("uvicorn.error")

UPLOAD_DIR = Path("uploads")
STATIC_DIR = Path("static")
ALLOWED_CONTENT_TYPES = {"application/pdf", "application/x-pdf", "application/octet-stream"}


def reindex_all_documents_if_needed() -> None:
    """Re-embed all PostgreSQL documents if ChromaDB used an older embedding model."""
    if not needs_reindex():
        return

    logger.info("Embedding model changed; re-indexing existing documents in ChromaDB...")
    reset_chroma_collection()

    db = SessionLocal()
    reindexed_docs = 0
    reindexed_chunks = 0
    try:
        docs = db.query(models.Document).order_by(models.Document.id.asc()).all()
        for doc in docs:
            pages = (
                db.query(models.DocumentPage)
                .filter(models.DocumentPage.document_id == doc.id)
                .order_by(models.DocumentPage.page_number.asc())
                .all()
            )
            pages_text = [page.text for page in pages]
            chunk_ids = store_document_chunks(doc.id, pages_text)
            reindexed_docs += 1
            reindexed_chunks += len(chunk_ids)
        logger.info(
            "Re-indexed %d documents (%d chunks) for the new embedding model.",
            reindexed_docs,
            reindexed_chunks,
        )
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create database tables, warm up reusable models/clients, and run startup checks."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    # Ensure newer columns/indexes exist on existing tables while preserving rows
    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE chat_messages "
                "ADD COLUMN IF NOT EXISTS source_pages JSON NOT NULL DEFAULT '[]'::json"
            )
        )
        conn.execute(
            text(
                "ALTER TABLE chat_messages "
                "ADD COLUMN IF NOT EXISTS answer_source VARCHAR NOT NULL DEFAULT 'document'"
            )
        )
        conn.execute(
            text(
                "ALTER TABLE documents "
                "ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES users(id) ON DELETE CASCADE"
            )
        )
        conn.execute(
            text(
                "ALTER TABLE documents "
                "ADD COLUMN IF NOT EXISTS suggested_questions JSON NOT NULL DEFAULT '[]'::json"
            )
        )
        conn.execute(
            text(
                "ALTER TABLE chat_messages "
                "ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES users(id) ON DELETE CASCADE"
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_documents_user_id ON documents (user_id)"
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_chat_messages_user_id ON chat_messages (user_id)"
            )
        )
        conn.execute(
            text(
                "ALTER TABLE users "
                "ADD COLUMN IF NOT EXISTS is_verified BOOLEAN NOT NULL DEFAULT TRUE"
            )
        )
        conn.execute(
            text("ALTER TABLE users ALTER COLUMN is_verified SET DEFAULT FALSE")
        )
    t_warm = perf_counter()
    warm_up_vector_store()
    reindex_all_documents_if_needed()
    warm_up_llm_client()
    logger.info(
        "Preloaded embedding model, ChromaDB, and LLM client in %.1f ms",
        (perf_counter() - t_warm) * 1000,
    )
    yield


app = FastAPI(
    title="SourceMate",
    description="Backend API for SourceMate, a PDF-based research assistant.",
    version="0.1.0",
    lifespan=lifespan,
)

STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_frontend():
    """Serve the SourceMate single-page HTML frontend."""
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/shared/{share_token}", include_in_schema=False)
def serve_shared_chat_page(share_token: str):
    """Serve the read-only shared chat UI view."""
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-store"},
    )


def validate_pdf_upload(file: UploadFile, content: bytes) -> str:
    """Validate that the uploaded file is a non-empty PDF and return a safe filename."""
    safe_name = Path(file.filename or "").name
    if not safe_name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Invalid file type. Only .pdf files are allowed.")

    if file.content_type:
        mime_type = file.content_type.split(";")[0].strip().lower()
        if mime_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=400, detail="Invalid content type. Expected a PDF file."
            )

    if not content:
        raise HTTPException(status_code=400, detail="The uploaded PDF file is empty.")

    # Every valid PDF starts with the '%PDF-' header signature
    if not content[:1024].lstrip().startswith(b"%PDF-"):
        raise HTTPException(
            status_code=400, detail="Invalid PDF file. File content is not a valid PDF."
        )

    return safe_name


def extract_pages_text(content: bytes) -> list[str]:
    """Extract text page by page from PDF bytes and reject empty/unreadable PDFs."""
    try:
        reader = PdfReader(BytesIO(content))
        if reader.is_encrypted:
            raise HTTPException(
                status_code=400, detail="Encrypted or password-protected PDFs are not supported."
            )
        if len(reader.pages) == 0:
            raise HTTPException(status_code=400, detail="The PDF has no pages.")

        pages_text = [page.extract_text() or "" for page in reader.pages]
    except HTTPException:
        raise
    except (PdfReadError, ValueError, TypeError, KeyError, IndexError) as exc:
        raise HTTPException(
            status_code=400, detail="Invalid or corrupted PDF file. Could not extract text."
        ) from exc

    if not any(page.strip() for page in pages_text):
        raise HTTPException(
            status_code=400,
            detail="The PDF contains no extractable text (it may be empty or a scanned image).",
        )

    return pages_text


EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def set_session_cookie(response: Response, raw_token: str) -> None:
    """Attach the HttpOnly session cookie to an auth response."""
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=SESSION_TTL_DAYS * 24 * 60 * 60,
    )


def serialize_user(user: models.User) -> dict:
    """Return safe public user fields."""
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "is_verified": bool(user.is_verified),
    }


def _build_token_action_url(request: Request, query_param: str, raw_token: str) -> str:
    """Build an auth action URL (reset or verification) pointing to the app root."""
    base_url = (
        os.getenv("APP_BASE_URL", "").strip().rstrip("/")
        or str(request.base_url).rstrip("/")
    )
    return f"{base_url}/?{query_param}={raw_token}"


def _claim_single_use_token_user(
    model_cls, raw_token: str, invalid_detail: str, db: Session
) -> models.User:
    """Atomically claim a valid single-use token and return its owning User."""
    cleaned = raw_token.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail=invalid_detail)

    token_hash = hash_token(cleaned)
    now = datetime.now(timezone.utc)
    claimed = (
        db.query(model_cls)
        .filter(
            model_cls.token_hash == token_hash,
            model_cls.used_at.is_(None),
            model_cls.expires_at > now,
        )
        .update({"used_at": now}, synchronize_session=False)
    )
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail=invalid_detail)

    token_row = db.query(model_cls).filter(model_cls.token_hash == token_hash).first()
    user = (
        db.query(models.User).filter(models.User.id == token_row.user_id).first()
        if token_row
        else None
    )
    if not user:
        db.rollback()
        raise HTTPException(status_code=400, detail=invalid_detail)

    return user


def get_owned_document_or_404(
    document_id: int, user_id: int, db: Session
) -> models.Document:
    """Fetch a Document only if it belongs to the current user, or raise 404."""
    document = (
        db.query(models.Document)
        .filter(
            models.Document.id == document_id,
            models.Document.user_id == user_id,
        )
        .first()
    )
    if not document:
        raise HTTPException(
            status_code=404,
            detail=f"Document with ID {document_id} was not found.",
        )
    return document


class SignupRequest(BaseModel):
    """Request body for registering a new user."""

    name: str = Field(..., min_length=1)
    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=8)


class LoginRequest(BaseModel):
    """Request body for logging into an existing account."""

    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=1)


@app.post("/auth/signup", status_code=201)
def signup(payload: SignupRequest, request: Request, db: Session = Depends(get_db)):
    """Register an unverified user, hash password with bcrypt, and email a verification link."""
    name = payload.name.strip()
    email = payload.email.strip().lower()
    if not name:
        raise HTTPException(status_code=400, detail="Name cannot be empty.")
    if not EMAIL_PATTERN.match(email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(payload.password) < 8:
        raise HTTPException(
            status_code=400, detail="Password must be at least 8 characters long."
        )

    try:
        email_settings = load_email_settings()
    except EmailConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        password_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    existing = db.query(models.User).filter(models.User.email == email).first()
    if existing:
        if not existing.is_verified:
            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists and is awaiting verification. Check your email or resend the verification link.",
            )
        raise HTTPException(
            status_code=409, detail="An account with this email already exists."
        )

    user = models.User(
        name=name, email=email, password_hash=password_hash, is_verified=False
    )
    try:
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="An account with this email already exists."
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to create user account."
        ) from exc

    raw_token, ttl_minutes = create_verification_token(user.id, db)
    verify_url = _build_token_action_url(request, "verify_token", raw_token)
    try:
        send_verification_email(
            to_email=user.email,
            recipient_name=user.name,
            verify_url=verify_url,
            ttl_minutes=ttl_minutes,
            settings=email_settings,
        )
    except EmailDeliveryError as exc:
        try:
            db.delete(user)
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Unable to send verification email right now. Please try again.",
        ) from exc

    return {
        "verification_required": True,
        "email": user.email,
        "message": (
            f"Account created! We sent a verification link to {user.email}. "
            "Please verify your email before logging in."
        ),
    }


@app.post("/auth/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    """Verify user credentials, enforce email verification, and issue a new session."""
    email = payload.email.strip().lower()
    user = db.query(models.User).filter(models.User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if not user.is_verified:
        raise HTTPException(
            status_code=403,
            detail="Please verify your email address before logging in. Check your inbox or resend the verification link.",
        )

    raw_token, _ = create_user_session(user.id, db)
    set_session_cookie(response, raw_token)
    return {
        "user": serialize_user(user),
        "access_token": raw_token,
        "token_type": "bearer",
    }


class VerifyEmailRequest(BaseModel):
    """Request body to verify a signup token."""

    token: str = Field(..., min_length=1)


class ResendVerificationRequest(BaseModel):
    """Request body to resend a signup verification email."""

    email: str = Field(..., min_length=3)


GENERIC_RESEND_VERIFICATION_MESSAGE = (
    "If an unverified account exists for that email address, a new verification link has been sent."
)


@app.post("/auth/verify-email")
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    """Consume a valid single-use verification token and activate the user's account."""
    invalid_msg = "This email verification link is invalid or has expired."
    try:
        user = _claim_single_use_token_user(
            models.EmailVerificationToken, payload.token, invalid_msg, db
        )
        user.is_verified = True
        (
            db.query(models.EmailVerificationToken)
            .filter(
                models.EmailVerificationToken.user_id == user.id,
                models.EmailVerificationToken.used_at.is_(None),
            )
            .delete(synchronize_session=False)
        )
        db.commit()
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to verify email address."
        ) from exc

    return {
        "verified": True,
        "message": "Email verified successfully! You can now log in.",
    }


@app.post("/auth/resend-verification")
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Resend a time-limited verification link without revealing account registration state."""
    email = payload.email.strip().lower()
    if not EMAIL_PATTERN.match(email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    try:
        email_settings = load_email_settings()
    except EmailConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    user = db.query(models.User).filter(models.User.email == email).first()
    if user and not user.is_verified:
        raw_token, ttl_minutes = create_verification_token(user.id, db)
        verify_url = _build_token_action_url(request, "verify_token", raw_token)
        try:
            send_verification_email(
                to_email=user.email,
                recipient_name=user.name,
                verify_url=verify_url,
                ttl_minutes=ttl_minutes,
                settings=email_settings,
            )
        except EmailDeliveryError:
            logger.warning("Failed to resend verification email for user_id=%s", user.id)
    else:
        hash_token(email)

    return {"message": GENERIC_RESEND_VERIFICATION_MESSAGE}


@app.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    """Revoke the active session token and clear the session cookie."""
    revoke_session_token(request, db)
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


class ForgotPasswordRequest(BaseModel):
    """Request body to initiate a password reset email."""

    email: str = Field(..., min_length=3)


class ResetPasswordRequest(BaseModel):
    """Request body to complete a single-use password reset."""

    token: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8)


GENERIC_FORGOT_PASSWORD_MESSAGE = (
    "If an account exists for that email address, a password reset link has been sent."
)


@app.post("/auth/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Send a time-limited, single-use reset link without revealing email existence."""
    email = payload.email.strip().lower()
    if not EMAIL_PATTERN.match(email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    try:
        email_settings = load_email_settings()
    except EmailConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    user = db.query(models.User).filter(models.User.email == email).first()
    if user:
        raw_token, ttl_minutes = create_password_reset_token(user.id, db)
        reset_url = _build_token_action_url(request, "reset_token", raw_token)
        try:
            send_password_reset_email(
                to_email=user.email,
                recipient_name=user.name,
                reset_url=reset_url,
                ttl_minutes=ttl_minutes,
                settings=email_settings,
            )
        except EmailDeliveryError:
            logger.warning("Failed to send password reset email for user_id=%s", user.id)
    else:
        # Avoid leaking whether an email is registered
        hash_token(email)

    return {"message": GENERIC_FORGOT_PASSWORD_MESSAGE}


@app.get("/auth/reset-password/validate")
def validate_reset_token(token: str = "", db: Session = Depends(get_db)):
    """Check whether a password reset token is valid and unused without revealing user info."""
    row = find_valid_reset_token(token, db)
    return {"valid": row is not None}


@app.post("/auth/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """Consume a valid single-use reset token and update the user's hashed password."""
    raw_token = payload.token.strip()
    if not raw_token:
        raise HTTPException(
            status_code=400,
            detail="This password reset link is invalid or has expired.",
        )

    if len(payload.new_password) < 8:
        raise HTTPException(
            status_code=400, detail="Password must be at least 8 characters long."
        )

    try:
        new_password_hash = hash_password(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        user = _claim_single_use_token_user(
            models.PasswordResetToken,
            payload.token,
            "This password reset link is invalid or has expired.",
            db,
        )
        user.password_hash = new_password_hash
        (
            db.query(models.UserSession)
            .filter(models.UserSession.user_id == user.id)
            .delete(synchronize_session=False)
        )
        db.commit()
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to update password."
        ) from exc

    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"message": "Password updated successfully. You can now log in."}


@app.get("/auth/me")
def get_me(current_user: models.User = Depends(get_current_user)):
    """Return the currently authenticated user's profile."""
    return {"user": serialize_user(current_user)}


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    """Confirm the API and PostgreSQL database connection are working."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503, detail="Database connection failed."
        ) from exc
    return {"status": "ok", "database": "connected"}


@app.post("/documents/upload", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload a PDF, extract text, save metadata in Postgres, and index chunks in ChromaDB."""
    content = await file.read()
    safe_name = validate_pdf_upload(file, content)
    pages_text = extract_pages_text(content)

    # Save the PDF file to the local uploads/ folder with a unique name
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    truncated_name = safe_name[-120:] if len(safe_name) > 120 else safe_name
    saved_path = UPLOAD_DIR / f"{uuid4().hex}_{truncated_name}"
    saved_path.write_bytes(content)

    chunk_ids: list[str] = []
    try:
        document = models.Document(
            user_id=current_user.id,
            filename=safe_name,
            file_path=str(saved_path),
            file_size=len(content),
            page_count=len(pages_text),
        )
        document.pages = [
            models.DocumentPage(page_number=idx, text=page_text)
            for idx, page_text in enumerate(pages_text, start=1)
        ]
        db.add(document)
        db.flush()  # Assigns document.id so ChromaDB metadata can reference it

        chunk_ids = store_document_chunks(document.id, pages_text)

        db.commit()
        db.refresh(document)
    except Exception as exc:
        db.rollback()
        delete_document_chunks(chunk_ids)
        saved_path.unlink(missing_ok=True)
        if isinstance(exc, SQLAlchemyError):
            raise HTTPException(
                status_code=500, detail="Failed to save document to database."
            ) from exc
        raise HTTPException(
            status_code=500, detail="Failed to store document chunks in ChromaDB."
        ) from exc

    return {
        "document_id": document.id,
        "page_count": document.page_count,
        "chunks_stored": len(chunk_ids),
    }


class AskRequest(BaseModel):
    """Request body for asking a question about a document."""

    document_id: int
    question: str = Field(..., min_length=1)
    top_k: int = Field(default=3, ge=1, le=20)


@app.post("/ask")
def ask_question(
    payload: AskRequest,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Search ChromaDB for relevant chunks and ask the LLM to answer using only them."""
    t_total_start = perf_counter()
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    t_db_lookup_start = perf_counter()
    document = get_owned_document_or_404(payload.document_id, current_user.id, db)
    recent_rows = (
        db.query(models.ChatMessage)
        .filter(
            models.ChatMessage.document_id == document.id,
            models.ChatMessage.user_id == current_user.id,
        )
        .order_by(models.ChatMessage.created_at.desc(), models.ChatMessage.id.desc())
        .limit(6)
        .all()
    )
    recent_history = [
        {
            "question": row.question,
            "answer": row.answer,
            "source_pages": row.source_pages or [],
        }
        for row in reversed(recent_rows)
    ]
    db_lookup_ms = (perf_counter() - t_db_lookup_start) * 1000

    input_language = detect_question_language(question)
    response_language = resolve_response_language(question)
    query_rewrite_ms = 0.0
    search_queries: list[str] = [question]
    if input_language == "hinglish" or (recent_history and looks_like_followup(question)):
        t_rewrite_start = perf_counter()
        try:
            search_queries = prepare_search_queries(
                question=question, history=recent_history, language=input_language
            )
        except LLMConfigurationError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        query_rewrite_ms = (perf_counter() - t_rewrite_start) * 1000

    chunks, embedding_ms, chroma_search_ms = search_document_chunks_timed(
        document_id=document.id,
        query=search_queries,
        top_k=payload.top_k,
    )

    t_llm_start = perf_counter()
    try:
        llm_result = generate_grounded_answer(
            question=question,
            chunks=chunks,
            language=response_language,
            history=recent_history,
        )
    except (LLMConfigurationError, LLMUnavailableError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    llm_ms = (perf_counter() - t_llm_start) * 1000

    t_db_save_start = perf_counter()
    try:
        chat_entry = models.ChatMessage(
            document_id=document.id,
            user_id=current_user.id,
            question=question,
            answer=llm_result["answer"],
            source_pages=llm_result["source_pages"],
            answer_source=llm_result["answer_source"],
        )
        db.add(chat_entry)
        db.commit()
        db.refresh(chat_entry)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to save chat message to database."
        ) from exc
    db_save_ms = (perf_counter() - t_db_save_start) * 1000

    total_ms = (perf_counter() - t_total_start) * 1000
    timings_ms = {
        "db_lookup_ms": round(db_lookup_ms, 1),
        "query_rewrite_ms": round(query_rewrite_ms, 1),
        "embedding_ms": round(embedding_ms, 1),
        "chroma_search_ms": round(chroma_search_ms, 1),
        "llm_ms": round(llm_ms, 1),
        "db_save_ms": round(db_save_ms, 1),
        "total_ms": round(total_ms, 1),
    }
    logger.info(
        "POST /ask doc=%s input_lang=%s response_lang=%s source=%s history=%d timings_ms=%s",
        document.id,
        input_language,
        response_language,
        llm_result["answer_source"],
        len(recent_history),
        timings_ms,
    )

    return {
        "chat_id": chat_entry.id,
        "document_id": document.id,
        "question": question,
        "detected_language": response_language,
        "input_language": input_language,
        "search_queries": search_queries,
        "answer_source": llm_result["answer_source"],
        "answer": llm_result["answer"],
        "source_pages": llm_result["source_pages"],
        "chunks": chunks,
        "feedback": None,
        "timings_ms": timings_ms,
    }


@app.post("/documents/{document_id}/summarize")
def summarize_document(
    document_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate and persist a concise, page-cited summary for an owned PDF."""
    t_total_start = perf_counter()

    t_db_lookup_start = perf_counter()
    document = get_owned_document_or_404(document_id, current_user.id, db)
    pages = (
        db.query(models.DocumentPage)
        .filter(models.DocumentPage.document_id == document.id)
        .order_by(models.DocumentPage.page_number.asc())
        .all()
    )
    db_lookup_ms = (perf_counter() - t_db_lookup_start) * 1000

    page_records = [
        {"page_number": p.page_number, "text": p.text} for p in pages
    ]
    if not any(p["text"] and p["text"].strip() for p in page_records):
        raise HTTPException(
            status_code=400,
            detail="No readable text found in this PDF to summarize.",
        )

    t_llm_start = perf_counter()
    try:
        summary_result = generate_pdf_summary(
            pages=page_records, filename=document.filename
        )
    except (LLMConfigurationError, LLMUnavailableError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    llm_ms = (perf_counter() - t_llm_start) * 1000

    prompt_label = "Summarize this PDF"
    t_db_save_start = perf_counter()
    try:
        chat_entry = models.ChatMessage(
            document_id=document.id,
            user_id=current_user.id,
            question=prompt_label,
            answer=summary_result["answer"],
            source_pages=summary_result["source_pages"],
            answer_source=summary_result["answer_source"],
        )
        db.add(chat_entry)
        db.commit()
        db.refresh(chat_entry)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to save summary to database."
        ) from exc
    db_save_ms = (perf_counter() - t_db_save_start) * 1000

    total_ms = (perf_counter() - t_total_start) * 1000
    timings_ms = {
        "db_lookup_ms": round(db_lookup_ms, 1),
        "query_rewrite_ms": 0.0,
        "embedding_ms": 0.0,
        "chroma_search_ms": 0.0,
        "llm_ms": round(llm_ms, 1),
        "db_save_ms": round(db_save_ms, 1),
        "total_ms": round(total_ms, 1),
    }
    logger.info(
        "POST /documents/%s/summarize pages=%d timings_ms=%s",
        document.id,
        len(page_records),
        timings_ms,
    )

    return {
        "chat_id": chat_entry.id,
        "document_id": document.id,
        "question": prompt_label,
        "answer_source": summary_result["answer_source"],
        "answer": summary_result["answer"],
        "source_pages": summary_result["source_pages"],
        "feedback": None,
        "timings_ms": timings_ms,
    }


@app.get("/documents")
def list_documents(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List uploaded PDF documents owned by the current user."""
    docs = (
        db.query(models.Document)
        .filter(models.Document.user_id == current_user.id)
        .order_by(models.Document.uploaded_at.desc(), models.Document.id.desc())
        .all()
    )
    return {
        "documents": [
            {
                "id": doc.id,
                "filename": doc.filename,
                "page_count": doc.page_count,
                "uploaded_at": doc.uploaded_at.isoformat(),
            }
            for doc in docs
        ]
    }


@app.get("/documents/{document_id}/suggestions")
def get_document_suggestions(
    document_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return 3 to 5 suggested questions generated from an owned PDF (cached in Postgres)."""
    document = get_owned_document_or_404(document_id, current_user.id, db)

    cached = [
        q for q in (document.suggested_questions or []) if isinstance(q, str) and q.strip()
    ]
    if len(cached) >= 3:
        return {"document_id": document.id, "questions": cached[:5]}

    pages = (
        db.query(models.DocumentPage)
        .filter(models.DocumentPage.document_id == document.id)
        .order_by(models.DocumentPage.page_number.asc())
        .all()
    )
    page_records = [{"page_number": p.page_number, "text": p.text} for p in pages]
    if not any(p["text"] and p["text"].strip() for p in page_records):
        return {"document_id": document.id, "questions": []}

    try:
        questions = generate_suggested_questions(
            pages=page_records, filename=document.filename
        )
    except (LLMConfigurationError, LLMUnavailableError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if questions:
        try:
            document.suggested_questions = questions
            db.commit()
        except SQLAlchemyError:
            db.rollback()

    return {"document_id": document.id, "questions": questions}


@app.get("/documents/{document_id}/pages/{page_number}")
def get_document_page(
    document_id: int,
    page_number: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the stored passage text for one page of an owned PDF document."""
    document = get_owned_document_or_404(document_id, current_user.id, db)

    if page_number < 1:
        raise HTTPException(status_code=404, detail="Page not found.")

    page = (
        db.query(models.DocumentPage)
        .filter(
            models.DocumentPage.document_id == document.id,
            models.DocumentPage.page_number == page_number,
        )
        .first()
    )
    if not page:
        raise HTTPException(
            status_code=404,
            detail=f"Page {page_number} was not found in document {document_id}.",
        )

    return {
        "document_id": document.id,
        "filename": document.filename,
        "page_number": page.page_number,
        "page_count": document.page_count,
        "text": page.text,
    }


@app.get("/documents/{document_id}/chats")
def get_document_chats(
    document_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the saved chat history for an owned document."""
    document = get_owned_document_or_404(document_id, current_user.id, db)

    messages = (
        db.query(models.ChatMessage)
        .filter(
            models.ChatMessage.document_id == document.id,
            models.ChatMessage.user_id == current_user.id,
        )
        .order_by(models.ChatMessage.created_at.asc(), models.ChatMessage.id.asc())
        .all()
    )

    feedback_map: dict[int, str] = {}
    message_ids = [msg.id for msg in messages]
    if message_ids:
        feedback_rows = (
            db.query(models.ChatFeedback)
            .filter(
                models.ChatFeedback.chat_message_id.in_(message_ids),
                models.ChatFeedback.user_id == current_user.id,
            )
            .all()
        )
        feedback_map = {row.chat_message_id: row.rating for row in feedback_rows}

    return {
        "document_id": document.id,
        "filename": document.filename,
        "chats": [
            {
                "id": msg.id,
                "document_id": msg.document_id,
                "question": msg.question,
                "answer": msg.answer,
                "source_pages": msg.source_pages or [],
                "answer_source": msg.answer_source or "document",
                "feedback": feedback_map.get(msg.id),
                "created_at": msg.created_at.isoformat(),
            }
            for msg in messages
        ],
    }


class ChatFeedbackRequest(BaseModel):
    """Request body for recording thumbs-up/down feedback on a chat answer."""

    rating: Literal["up", "down"] | None = None


@app.post("/chats/{chat_id}/feedback")
def save_chat_feedback(
    chat_id: int,
    payload: ChatFeedbackRequest,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save or update thumbs-up/down feedback linked to an owned chat answer and user."""
    chat_message = (
        db.query(models.ChatMessage)
        .join(models.Document, models.ChatMessage.document_id == models.Document.id)
        .filter(
            models.ChatMessage.id == chat_id,
            models.ChatMessage.user_id == current_user.id,
            models.Document.user_id == current_user.id,
        )
        .first()
    )
    if not chat_message:
        raise HTTPException(
            status_code=404,
            detail=f"Chat answer with ID {chat_id} was not found.",
        )

    existing = (
        db.query(models.ChatFeedback)
        .filter(
            models.ChatFeedback.chat_message_id == chat_message.id,
            models.ChatFeedback.user_id == current_user.id,
        )
        .first()
    )

    try:
        if payload.rating is None:
            if existing:
                db.delete(existing)
                db.commit()
            return {
                "chat_id": chat_message.id,
                "user_id": current_user.id,
                "rating": None,
            }

        if existing:
            existing.rating = payload.rating
        else:
            db.add(
                models.ChatFeedback(
                    chat_message_id=chat_message.id,
                    user_id=current_user.id,
                    rating=payload.rating,
                )
            )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to save answer feedback."
        ) from exc

    return {
        "chat_id": chat_message.id,
        "user_id": current_user.id,
        "rating": payload.rating,
    }


def _build_export_filename(filename: str, document_id: int) -> tuple[str, str]:
    """Return (ascii_fallback_filename, content_disposition_header) for TXT export."""
    stem = Path(filename or "").stem
    ascii_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-") or f"document_{document_id}"
    utf8_stem = re.sub(r'[\\/:*?"<>|\r\n]+', "_", stem).strip(" ._") or f"document_{document_id}"
    ascii_name = f"{ascii_stem}_chat.txt"
    utf8_name = f"{utf8_stem}_chat.txt"
    disposition = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(utf8_name)}"
    return ascii_name, disposition


def _format_chat_citations(source_pages: list[int], answer_source: str) -> str:
    """Format page citations and source label cleanly for TXT export."""
    pages = [p for p in (source_pages or []) if isinstance(p, int)]
    if pages:
        page_label = ", ".join(f"Page {p}" for p in pages)
        if answer_source == "document_and_general":
            return f"{page_label} (plus general info outside PDF)"
        return page_label
    if answer_source == "outside_document":
        return "Outside the document (General info)"
    if answer_source == "document_and_general":
        return "Includes general info outside PDF"
    return "None (no matching pages in PDF)"


def _format_chat_export_txt(
    document: models.Document,
    user: models.User,
    messages: list[models.ChatMessage],
) -> str:
    """Build a clean, readable plain-text transcript with questions, answers, and citations."""
    exported_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    divider = "=" * 64
    turn_divider = "-" * 64

    lines = [
        "SourceMate - Chat Export",
        divider,
        f"Document : {document.filename} (Document ID #{document.id}, {document.page_count} pages)",
        f"Account  : {user.name} ({user.email})",
        f"Exported : {exported_at}",
        f"Messages : {len(messages)}",
        divider,
        "",
    ]

    for idx, msg in enumerate(messages, start=1):
        created = msg.created_at
        if created is not None:
            if created.tzinfo is not None:
                ts_label = created.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            else:
                ts_label = created.strftime("%Y-%m-%d %H:%M:%S")
        else:
            ts_label = "Unknown time"

        citation_text = _format_chat_citations(
            msg.source_pages or [], msg.answer_source or "document"
        )

        lines.extend(
            [
                f"[{idx}] {ts_label}",
                "Question:",
                (msg.question or "").strip(),
                "",
                "Answer:",
                (msg.answer or "").strip(),
                "",
                f"Citations: {citation_text}",
                turn_divider,
                "",
            ]
        )

    return "\n".join(lines)


@app.get("/documents/{document_id}/chats/export")
def export_document_chats(
    document_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Download the owned document's saved chat history as a readable TXT file."""
    document = get_owned_document_or_404(document_id, current_user.id, db)

    messages = (
        db.query(models.ChatMessage)
        .filter(
            models.ChatMessage.document_id == document.id,
            models.ChatMessage.user_id == current_user.id,
        )
        .order_by(models.ChatMessage.created_at.asc(), models.ChatMessage.id.asc())
        .all()
    )

    if not messages:
        raise HTTPException(
            status_code=400,
            detail="No chat history found for this document to export.",
        )

    txt_content = _format_chat_export_txt(document, current_user, messages)
    _, content_disposition = _build_export_filename(document.filename, document.id)

    return Response(
        content=txt_content,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": content_disposition,
            "Cache-Control": "no-store",
        },
    )


def _build_share_url(request: Request, share_token: str) -> str:
    """Build an external-ready read-only share URL."""
    base_url = (
        os.getenv("APP_BASE_URL", "").strip().rstrip("/")
        or str(request.base_url).rstrip("/")
    )
    return f"{base_url}/shared/{share_token}"


@app.get("/documents/{document_id}/share")
def get_document_share_status(
    document_id: int,
    request: Request,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return whether an active read-only share link exists for an owned document's chat."""
    document = get_owned_document_or_404(document_id, current_user.id, db)
    active_link = (
        db.query(models.SharedChatLink)
        .filter(
            models.SharedChatLink.document_id == document.id,
            models.SharedChatLink.user_id == current_user.id,
            models.SharedChatLink.revoked_at.is_(None),
        )
        .order_by(models.SharedChatLink.created_at.desc(), models.SharedChatLink.id.desc())
        .first()
    )
    if not active_link:
        return {
            "document_id": document.id,
            "active": False,
            "share_url": None,
            "created_at": None,
        }
    return {
        "document_id": document.id,
        "active": True,
        "share_url": _build_share_url(request, active_link.share_token),
        "created_at": active_link.created_at.isoformat(),
    }


@app.post("/documents/{document_id}/share")
def create_document_share_link(
    document_id: int,
    request: Request,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create (or return existing active) revocable read-only share link for an owned chat."""
    document = get_owned_document_or_404(document_id, current_user.id, db)

    has_messages = (
        db.query(models.ChatMessage.id)
        .filter(
            models.ChatMessage.document_id == document.id,
            models.ChatMessage.user_id == current_user.id,
        )
        .first()
    )
    if not has_messages:
        raise HTTPException(
            status_code=400,
            detail="Ask a question first before creating a share link.",
        )

    existing = (
        db.query(models.SharedChatLink)
        .filter(
            models.SharedChatLink.document_id == document.id,
            models.SharedChatLink.user_id == current_user.id,
            models.SharedChatLink.revoked_at.is_(None),
        )
        .order_by(models.SharedChatLink.created_at.desc(), models.SharedChatLink.id.desc())
        .first()
    )
    if existing:
        return {
            "document_id": document.id,
            "active": True,
            "share_url": _build_share_url(request, existing.share_token),
            "created_at": existing.created_at.isoformat(),
        }

    try:
        link = models.SharedChatLink(
            document_id=document.id,
            user_id=current_user.id,
            share_token=secrets.token_urlsafe(24),
        )
        db.add(link)
        db.commit()
        db.refresh(link)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to create share link."
        ) from exc

    return {
        "document_id": document.id,
        "active": True,
        "share_url": _build_share_url(request, link.share_token),
        "created_at": link.created_at.isoformat(),
    }


@app.delete("/documents/{document_id}/share")
def revoke_document_share_link(
    document_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Revoke any active read-only share links for an owned document's chat."""
    document = get_owned_document_or_404(document_id, current_user.id, db)
    now = datetime.now(timezone.utc)
    try:
        (
            db.query(models.SharedChatLink)
            .filter(
                models.SharedChatLink.document_id == document.id,
                models.SharedChatLink.user_id == current_user.id,
                models.SharedChatLink.revoked_at.is_(None),
            )
            .update({"revoked_at": now}, synchronize_session=False)
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to revoke share link."
        ) from exc

    return {"document_id": document.id, "active": False, "revoked": True}


@app.get("/api/shared/{share_token}")
def get_shared_chat_readonly(
    share_token: str,
    response: Response,
    db: Session = Depends(get_db),
):
    """Public read-only view of a shared chat; never exposes the PDF file or user data."""
    response.headers["Cache-Control"] = "no-store"
    cleaned = share_token.strip()
    if not cleaned:
        raise HTTPException(
            status_code=404, detail="This shared chat link is invalid or has been revoked."
        )

    link = (
        db.query(models.SharedChatLink)
        .filter(
            models.SharedChatLink.share_token == cleaned,
            models.SharedChatLink.revoked_at.is_(None),
        )
        .first()
    )
    if not link:
        raise HTTPException(
            status_code=404, detail="This shared chat link is invalid or has been revoked."
        )

    document = (
        db.query(models.Document)
        .filter(models.Document.id == link.document_id)
        .first()
    )
    if not document:
        raise HTTPException(
            status_code=404, detail="This shared chat link is invalid or has been revoked."
        )

    messages = (
        db.query(models.ChatMessage)
        .filter(
            models.ChatMessage.document_id == link.document_id,
            models.ChatMessage.user_id == link.user_id,
        )
        .order_by(models.ChatMessage.created_at.asc(), models.ChatMessage.id.asc())
        .all()
    )

    return {
        "title": document.filename,
        "shared_at": link.created_at.isoformat(),
        "chats": [
            {
                "question": msg.question,
                "answer": msg.answer,
                "source_pages": msg.source_pages or [],
                "answer_source": msg.answer_source or "document",
                "created_at": msg.created_at.isoformat(),
            }
            for msg in messages
        ],
    }


@app.delete("/documents/{document_id}")
def delete_document(
    document_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete an owned PDF from PostgreSQL, ChromaDB, and the local uploads folder."""
    document = get_owned_document_or_404(document_id, current_user.id, db)
    file_path = Path(document.file_path)

    try:
        db.delete(document)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to delete document from database."
        ) from exc

    delete_document_from_chroma(document_id)
    file_path.unlink(missing_ok=True)

    return {"status": "deleted", "document_id": document_id}
