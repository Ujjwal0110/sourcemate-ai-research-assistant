# SourceMate

**SourceMate** is a multi-user, PDF-based research assistant built with FastAPI, PostgreSQL, ChromaDB, Sentence Transformers, Google Gemini, and a vanilla HTML/CSS/JavaScript web interface. Users can upload text-based PDFs, ask multi-turn questions in English, Hindi, or Roman-script Hinglish, inspect clickable page citations, summarize documents, export chats, rate answers, and manage their own private library.

---

## Features

- **User Accounts & Authentication**
  - Sign up, email verification, resend verification, log in, log out, and verify session endpoints (`POST /auth/signup`, `POST /auth/verify-email`, `POST /auth/resend-verification`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`).
  - Passwords are hashed with `bcrypt` (`min_length=8` on signup/reset, maximum `72` bytes).
  - New signups receive a time-limited, single-use verification link via SMTP (`email_verification_tokens`, SHA-256 token hashes, default `60`-minute TTL) and must verify their email before logging in (`403` if unverified, with a resend option). Existing accounts created prior to email verification remain verified.
  - Server-side sessions (`secrets.token_urlsafe(32)`, `7`-day expiry) are stored as SHA-256 hashes in PostgreSQL (`user_sessions`) and sent via both an `HttpOnly` cookie (`sourcemate_session`) and Bearer `access_token`.
  - Per-user ownership enforcement isolates documents, pages, chats, exports, suggestions, and feedback (`404` returned if missing or owned by another user).

- **Forgot & Reset Password Flow**
  - Time-limited, single-use reset links emailed via SMTP (`POST /auth/forgot-password`, `GET /auth/reset-password/validate`, `POST /auth/reset-password`).
  - Reset tokens are stored strictly as SHA-256 hashes (`password_reset_tokens`, default `30`-minute TTL), older unused tokens are invalidated on new requests, and active user sessions are revoked upon password reset.
  - `/auth/forgot-password` returns a uniform response without revealing whether an email address is registered.

- **PDF Upload, Extraction & Deletion**
  - Validates `.pdf` extension, MIME type (`application/pdf`, `application/x-pdf`, `application/octet-stream`), non-empty upload, and `%PDF-` header signature; rejects encrypted/password-protected, corrupted, 0-page, or text-less (scanned) PDFs.
  - Extracts text page by page with `pypdf`, saves metadata and page text in PostgreSQL, indexes chunks in ChromaDB, and stores the uploaded PDF file under `uploads/`.
  - `DELETE /documents/{document_id}` deletes the PDF from PostgreSQL (cascading pages, chats, and feedback), ChromaDB, and `uploads/`.

- **Multilingual RAG & Query Rewriting**
  - Splits each page into `500`-character chunks with `100`-character overlap (Unicode NFC normalized) and generates embeddings using `paraphrase-multilingual-MiniLM-L12-v2`.
  - Preloads the embedding model, ChromaDB collection (`sourcemate_chunks`), and Gemini client once at startup, and automatically re-indexes existing PostgreSQL documents if ChromaDB was previously indexed with a different embedding model.
  - Detects English, Hindi (Devanagari), and Roman-script Hinglish questions, rewrites Hinglish or follow-up questions (using up to the last `6` turns) into standalone English and Devanagari Hindi search queries, and merges top-matching chunks from ChromaDB.

- **Grounded Answers, Language Control & Clickable Citations**
  - Calls Google Gemini (`gemini-3.5-flash-lite` by default) with structured output (`answer_source`: `document`, `document_and_general`, `outside_document`, or `not_found`) and validates `source_pages` strictly against the retrieved chunk page numbers.
  - Honors explicit response-language requests (such as `"translate in Hindi"`, `"answer in Hindi"`, `"Hindi me batao"`, `"in English"`, or `"explain in Hinglish"`) to override the detected question language; otherwise replies in the question’s language style.
  - Clickable `Page X` citation badges in the Web UI call `GET /documents/{document_id}/pages/{page_number}` to show the cited passage and page number from the user’s PDF.

- **Summarize, Suggested Questions, Download, Share & Answer Feedback**
  - **Summarize PDF** (`POST /documents/{document_id}/summarize`): builds a concise, page-cited summary from stored document pages and saves it to chat history.
  - **Suggested Questions** (`GET /documents/{document_id}/suggestions`): generates 3–5 PDF-grounded questions and caches them per document in PostgreSQL.
  - **Download chat** (`GET /documents/{document_id}/chats/export`): saves an owned document’s conversation as a readable UTF-8 `.txt` file containing timestamps, questions, answers, and page citations.
  - **Share chat** (`POST /documents/{document_id}/share`, `DELETE /documents/{document_id}/share`, `GET /shared/{share_token}`): generates a revocable, **read-only** share link (`/shared/<token>`) that lets anyone with the link view that chat’s questions, answers, and page numbers without exposing the original PDF file, page text, user account details, or other documents. Share links become accessible to other users after deploying SourceMate on a reachable server/domain (`APP_BASE_URL`), and can be revoked at any time (`404` afterward).
  - **Answer Feedback** (`POST /chats/{chat_id}/feedback`): saves or toggles thumbs-up (`"up"`) / thumbs-down (`"down"`) ratings per user and answer in PostgreSQL.
  - Tracks per-step latency in `timings_ms` (`db_lookup_ms`, `query_rewrite_ms`, `embedding_ms`, `chroma_search_ms`, `llm_ms`, `db_save_ms`, `total_ms`).

- **Web UI**
  - Built with vanilla HTML/CSS/JavaScript (`static/index.html`, `static/styles.css`, `static/app.js`), featuring auth screens (Login, Sign Up, Forgot Password, Reset Password), drag-and-drop upload with XHR progress bar, document search, clickable suggestion chips, inline citation previews, **Download chat** and **Share chat** controls (with copy/revoke modal and read-only `/shared/{share_token}` view), responsive mobile sidebar, and a persistent **Light / Dark / System** theme switcher.

---

## Tech Stack

- **Backend**: FastAPI, Uvicorn (`uvicorn[standard]`), Pydantic
- **Database**: PostgreSQL, SQLAlchemy (`>=2.0,<2.1`), `psycopg2-binary`
- **Vector Store & Embeddings**: ChromaDB (`chromadb`), Sentence Transformers (`paraphrase-multilingual-MiniLM-L12-v2`), `transformers<5.0`, `regex<2026.12`
- **PDF Processing**: `pypdf`
- **LLM**: Google Gemini via `google-genai>=3.2.0` (default model: `gemini-3.5-flash-lite`)
- **Authentication & Email**: `bcrypt`, Python standard library (`hashlib`, `secrets`, `smtplib`, `email.message.EmailMessage`)
- **Configuration & Frontend**: `python-dotenv`, `python-multipart`, vanilla HTML, CSS, and JavaScript

---

## Project Structure

```text
├── main.py             # FastAPI app, startup lifecycle, migrations, and all API routes
├── database.py         # SQLAlchemy engine, SessionLocal, and Base configuration
├── models.py           # PostgreSQL ORM models (8 tables)
├── auth.py             # bcrypt password hashing, SHA-256 session & reset token helpers
├── email_utils.py      # SMTP configuration loader and password reset email sender
├── language_utils.py   # Question language detection, explicit overrides, follow-up detection
├── llm.py              # Gemini client, query rewriting, grounded QA, summaries, suggestions
├── vector_store.py     # Text chunking, Sentence Transformer embeddings, ChromaDB search
├── static/
│   ├── index.html      # Single-page UI markup (Auth screens + Research Workspace)
│   ├── styles.css      # Light/Dark theme styles and responsive layout
│   └── app.js          # Frontend state, fetch/XHR calls, theme syncing, UI interactions
├── requirements.txt    # Python dependencies
├── .env.example        # Sample environment configuration
└── .gitignore          # Excludes .env, .venv/, uploads/, chroma_db/, and cache files
```

---

## Database & Storage

### PostgreSQL Schema (`models.py`)

Tables are created automatically at startup via `Base.metadata.create_all(bind=engine)`, with non-destructive `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` statements in `main.py` (`lifespan`) to upgrade existing tables safely:

| Table | Purpose | Key Columns |
| --- | --- | --- |
| `users` | Registered accounts | `id`, `name`, `email` (unique), `password_hash`, `is_verified`, `created_at` |
| `user_sessions` | Active hashed login sessions | `id`, `user_id` (`FK -> users.id`), `token_hash` (SHA-256, unique), `expires_at`, `created_at` |
| `email_verification_tokens` | Single-use hashed signup verification tokens | `id`, `user_id` (`FK -> users.id`), `token_hash` (SHA-256, unique), `expires_at`, `used_at`, `created_at` |
| `password_reset_tokens` | Single-use hashed reset tokens | `id`, `user_id` (`FK -> users.id`), `token_hash` (SHA-256, unique), `expires_at`, `used_at`, `created_at` |
| `documents` | Uploaded PDF metadata & cached suggestions | `id`, `user_id` (`FK -> users.id`), `filename`, `file_path`, `file_size`, `page_count`, `suggested_questions` (JSON), `uploaded_at` |
| `document_pages` | Extracted text per PDF page | `id`, `document_id` (`FK -> documents.id`), `page_number`, `text` |
| `chat_messages` | Saved Q&A turns and citations | `id`, `document_id` (`FK -> documents.id`), `user_id` (`FK -> users.id`), `question`, `answer`, `source_pages` (JSON), `answer_source`, `created_at` |
| `chat_feedback` | Per-user thumbs-up/down answer ratings | `id`, `chat_message_id` (`FK -> chat_messages.id`), `user_id` (`FK -> users.id`), `rating` (`up`/`down`), `created_at`, `updated_at` (`unique(chat_message_id, user_id)`) |
| `shared_chat_links` | Revocable, read-only public chat share tokens | `id`, `document_id` (`FK -> documents.id`), `user_id` (`FK -> users.id`), `share_token` (unique), `revoked_at`, `created_at` |

### Persistent Local Storage

- **ChromaDB (`chroma_db/`)**: Persistent collection `sourcemate_chunks` storing embedded text chunks and metadata (`document_id`, `page_number`, `chunk_index`).
- **Uploaded PDFs (`uploads/`)**: Raw PDF files saved locally with UUID-prefixed filenames.

---

## Setup Instructions

1. **Create and activate a virtual environment**

   On Windows (PowerShell):
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

   On macOS / Linux:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```
   *(On Windows, if an Application Control policy blocks `pip.exe`, run `.venv\Scripts\python.exe -m pip install -r requirements.txt`.)*

3. **Create the PostgreSQL database**

   Ensure PostgreSQL is running, then create the database:
   ```sql
   CREATE DATABASE sourcemate;
   ```

4. **Configure environment variables**

   Copy `.env.example` to `.env`:
   - Windows (PowerShell): `Copy-Item .env.example .env`
   - macOS / Linux: `cp .env.example .env`

   Update `.env` with your configuration:
   ```env
   # PostgreSQL (or set DATABASE_URL instead)
   DB_HOST=localhost
   DB_PORT=5432
   DB_NAME=sourcemate
   DB_USER=postgres
   DB_PASSWORD=your_postgres_password

   # Google Gemini API
   GEMINI_API_KEY=your_gemini_api_key
   GEMINI_MODEL=gemini-3.5-flash-lite

   # SMTP email settings (required only for Forgot Password emails)
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USER=your_email@gmail.com
   SMTP_PASSWORD=your_app_password
   SMTP_FROM_EMAIL=your_email@gmail.com
   SMTP_USE_TLS=true
   # SMTP_USE_SSL=false
   # APP_BASE_URL=http://127.0.0.1:8000
   # RESET_TOKEN_TTL_MINUTES=30
   ```

---

## How to Run the App

Start the FastAPI server from the project root:

```bash
uvicorn main:app --reload
```

*(On Windows, if `uvicorn.exe` is blocked by Application Control, run:)*
```powershell
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

On startup, SourceMate creates `uploads/` and `chroma_db/` if needed, ensures PostgreSQL tables/columns exist, and preloads the Sentence Transformer model, ChromaDB collection, and Gemini client.

Once started, open:
- **Web UI**: [http://127.0.0.1:8000](http://127.0.0.1:8000)
- **Interactive API Docs (Swagger)**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

### Download vs. Share Chat

- **Download chat**: Click **Download chat** in the chat header (`GET /documents/{document_id}/chats/export`) to save the active document’s conversation locally as a `.txt` file with timestamps, questions, answers, and page citations.
- **Share chat**: Click **Share chat** beside **Download chat** to generate a revocable `/shared/<token>` link (`POST /documents/{document_id}/share`). Anyone with the link can open a **read-only** view (`GET /shared/{share_token}`) showing only the conversation title, questions, answers, and page numbers—your original PDF, full page text, account info, and other documents are never exposed.
  - When running locally on `127.0.0.1:8000`, links only open on your own machine; once SourceMate is deployed on a public server/domain (optionally set `APP_BASE_URL` in `.env`), share links work for other users.
  - Click **Revoke link** (`DELETE /documents/{document_id}/share`) at any time to immediately disable the link (`404`).

---

## API Endpoints Summary

| Endpoint | Auth Required | Description |
| --- | --- | --- |
| `GET /` | No | Serves the SourceMate Web UI (`static/index.html`) |
| `GET /health` | No | Checks API and PostgreSQL connectivity |
| `POST /auth/signup` | No | Registers an unverified user (`201`) and emails a single-use verification link |
| `POST /auth/verify-email` | No | Consumes a verification token and activates the user account |
| `POST /auth/resend-verification` | No | Resends a verification link without revealing registration state |
| `POST /auth/login` | No | Authenticates verified credentials and creates a new session (`403` if unverified) |
| `POST /auth/logout` | Optional | Revokes current session token and clears session cookie |
| `GET /auth/me` | Yes | Returns the logged-in user’s profile |
| `POST /auth/forgot-password` | No | Emails a time-limited, single-use reset link without revealing account existence |
| `GET /auth/reset-password/validate` | No | Checks whether a `token` query parameter is valid and unused |
| `POST /auth/reset-password` | No | Consumes a reset token, hashes the new password, and revokes old sessions |
| `POST /documents/upload` | Yes | Uploads, validates, extracts, chunks, and indexes a PDF (`201`) |
| `GET /documents` | Yes | Lists PDFs owned by the logged-in user |
| `GET /documents/{document_id}/suggestions` | Yes | Returns 3–5 cached or newly generated questions from an owned PDF |
| `POST /ask` | Yes | Retrieves top matching chunks (`top_k=3` default) and generates a cited answer |
| `POST /documents/{document_id}/summarize` | Yes | Generates and saves a cited PDF summary |
| `GET /documents/{document_id}/pages/{page_number}` | Yes | Returns stored text for one page of an owned PDF |
| `GET /documents/{document_id}/chats` | Yes | Returns saved chat messages and user feedback ratings for an owned PDF |
| `GET /documents/{document_id}/chats/export` | Yes | Downloads an owned PDF’s chat history as a `.txt` file (**Download chat**) |
| `GET /documents/{document_id}/share` | Yes | Checks whether an active read-only share link exists for an owned chat |
| `POST /documents/{document_id}/share` | Yes | Creates (or returns) a revocable read-only share link (**Share chat**) |
| `DELETE /documents/{document_id}/share` | Yes | Revokes the active share link for an owned document’s chat |
| `GET /shared/{share_token}` | No | Serves the read-only shared chat UI page |
| `GET /api/shared/{share_token}` | No | Returns read-only shared questions, answers, and page numbers (no PDF file or user data) |
| `POST /chats/{chat_id}/feedback` | Yes | Saves, updates, or clears `"up"`/`"down"` feedback linked to user and answer |
| `DELETE /documents/{document_id}` | Yes | Deletes an owned PDF from PostgreSQL, ChromaDB, and `uploads/` |
