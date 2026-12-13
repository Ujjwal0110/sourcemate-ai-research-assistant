import os
from typing import Literal

from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel, Field, ValidationError

from language_utils import QuestionLanguage, normalize_hinglish_locally

load_dotenv()

DEFAULT_MODEL = "gemini-3.5-flash-lite"

AnswerSource = Literal[
    "document",
    "document_and_general",
    "outside_document",
    "not_found",
]

SYSTEM_INSTRUCTION = (
    "You are SourceMate, a helpful, honest multilingual PDF research assistant.\n"
    "You receive Conversation History (previous turns about this PDF), PDF Excerpts "
    "labeled with [Page N], the user's current Question, and the required Response Language.\n\n"
    "Rules:\n"
    "1. Use Conversation History to understand follow-up questions and pronouns "
    "(such as 'it', 'that', 'iske', 'uska'), while still grounding document claims "
    "in the provided PDF Excerpts.\n"
    "2. Never invent facts about the PDF or fabricate page numbers. Only list page "
    "numbers in source_pages that directly appear in [Page N] headers of the PDF Excerpts "
    "you relied on.\n"
    "3. Choose answer_source carefully:\n"
    "   - 'document': The PDF Excerpts directly answer the question. Cite exact source_pages.\n"
    "   - 'document_and_general': Part of the answer comes from the PDF Excerpts (cite "
    "exact source_pages) AND the user also asked for related background/explanation not in "
    "the PDF. Clearly label the outside part (e.g., 'Outside the PDF (general explanation): ...').\n"
    "   - 'outside_document': The question is a related conceptual/general question not "
    "directly covered in the PDF Excerpts. Provide a helpful, accurate general explanation, "
    "clearly label it at the beginning as outside the uploaded PDF, and set source_pages to [].\n"
    "   - 'not_found': The question asks for a specific private/document fact (e.g. a phone "
    "number, grade, or detail) that is missing from the PDF and cannot be answered by general "
    "knowledge. State clearly that the PDF does not contain it, and set source_pages to [].\n"
    "4. Always write the entire answer (including any 'outside the PDF' label or translated "
    "content) strictly in the requested Response Language and script, overriding the language "
    "of the PDF excerpts or earlier conversation turns whenever requested."
)

LANGUAGE_DIRECTIVES: dict[QuestionLanguage, str] = {
    "english": (
        "English (write the entire answer in clear natural English, even if the PDF "
        "or previous messages are in Hindi or Hinglish)"
    ),
    "hindi": (
        "Hindi in Devanagari script ONLY (देवनागरी हिंदी, e.g., 'यह दस्तावेज़...'). "
        "Even if the question or PDF excerpts are written in English or Roman script, "
        "write your entire answer in natural Hindi using Devanagari script."
    ),
    "hinglish": (
        "natural conversational Hinglish using Roman/Latin script ONLY "
        "(do NOT use Devanagari script; keep technical terms in English)"
    ),
}

NO_TEXT_MESSAGES: dict[QuestionLanguage, str] = {
    "english": "This PDF has no searchable text to answer your question.",
    "hindi": "इस PDF में आपके प्रश्न का उत्तर देने के लिए कोई पठनीय टेक्स्ट नहीं है।",
    "hinglish": "Is PDF me aapke question ka answer dene ke liye koi searchable text nahi hai.",
}

_genai_client: genai.Client | None = None
_cached_api_key: str | None = None


class LLMConfigurationError(Exception):
    """Raised when the LLM API key or configuration is missing."""


class LLMUnavailableError(Exception):
    """Raised when the LLM service cannot be reached or returns an invalid response."""


class SearchQueries(BaseModel):
    """Standalone English and Hindi search queries for vector retrieval."""

    english_query: str = Field(
        description="Standalone English search query resolved with conversation context."
    )
    hindi_query: str = Field(
        description="Standalone Hindi (Devanagari) search query resolved with conversation context."
    )


class GroundedAnswer(BaseModel):
    """Structured response returned by the LLM."""

    answer_source: AnswerSource = Field(
        description=(
            "Whether the answer comes from 'document', 'document_and_general', "
            "'outside_document', or 'not_found'."
        )
    )
    answer: str = Field(
        description=(
            "Natural answer in the requested Response Language. Clearly label any "
            "general explanation that is outside the uploaded PDF."
        )
    )
    source_pages: list[int] = Field(
        description=(
            "Unique [Page N] numbers from the PDF Excerpts used to support document "
            "claims, or [] if answer_source is 'outside_document' or 'not_found'."
        )
    )


def get_genai_client() -> genai.Client:
    """Return a cached Gemini client built once from GEMINI_API_KEY in .env."""
    global _genai_client, _cached_api_key

    if _genai_client is None:
        load_dotenv(override=True)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise LLMConfigurationError(
            "LLM is unavailable because GEMINI_API_KEY is not configured in .env."
        )

    if _genai_client is None or _cached_api_key != api_key:
        _genai_client = genai.Client(api_key=api_key)
        _cached_api_key = api_key

    return _genai_client


def warm_up_llm_client() -> None:
    """Initialize the reusable Gemini client at startup if configured."""
    try:
        get_genai_client()
    except LLMConfigurationError:
        pass


def format_history_block(history: list[dict]) -> str:
    """Format recent conversation turns concisely for prompts."""
    if not history:
        return "None"

    lines: list[str] = []
    for idx, turn in enumerate(history, start=1):
        pages = turn.get("source_pages") or []
        cite = f" (Pages: {pages})" if pages else ""
        lines.append(f"Turn {idx} User: {turn.get('question', '')}")
        lines.append(f"Turn {idx} Assistant{cite}: {turn.get('answer', '')}")
    return "\n".join(lines)


def prepare_search_queries(
    question: str,
    history: list[dict] | None = None,
    language: QuestionLanguage = "english",
) -> list[str]:
    """Rewrite a follow-up or Hinglish question into standalone English + Hindi queries."""
    fallback = (
        normalize_hinglish_locally(question) if language == "hinglish" else question
    )
    history_text = format_history_block(history or [])

    try:
        client = get_genai_client()
        model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
        interaction = client.interactions.create(
            model=model_name,
            input=(
                f"Recent Conversation:\n{history_text}\n\n"
                f"Current Question ({language}): {question}\n\n"
                "Rewrite the Current Question into standalone English and Devanagari Hindi "
                "search queries for retrieving PDF chunks. Resolve pronouns using Recent "
                "Conversation and keep technical names intact."
            ),
            system_instruction=(
                "You rewrite follow-up or Roman-script Hinglish questions into clean, "
                "standalone English and Devanagari Hindi search queries for vector search."
            ),
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": SearchQueries.model_json_schema(),
            },
            store=False,
            timeout=10.0,
        )
        if not interaction.output_text:
            return [fallback, question]

        parsed = SearchQueries.model_validate_json(interaction.output_text)
        queries = [
            q.strip()
            for q in (parsed.english_query, parsed.hindi_query)
            if q and q.strip()
        ]
        return queries or [fallback, question]
    except LLMConfigurationError:
        raise
    except Exception:
        return [fallback, question]


def rewrite_hinglish_query(question: str) -> list[str]:
    """Backwards-compatible wrapper for rewriting standalone Hinglish queries."""
    return prepare_search_queries(question=question, history=[], language="hinglish")


def build_context_prompt(
    question: str,
    chunks: list[dict],
    language: QuestionLanguage = "english",
    history: list[dict] | None = None,
) -> str:
    """Format conversation history, PDF excerpts with page numbers, and the question."""
    excerpts = []
    for chunk in chunks:
        page_num = chunk.get("page_number")
        text = chunk.get("text", "")
        excerpts.append(f"[Page {page_num}]\n{text}")

    context_block = "\n\n---\n\n".join(excerpts)
    history_block = format_history_block(history or [])
    language_directive = LANGUAGE_DIRECTIVES.get(language, LANGUAGE_DIRECTIVES["english"])

    return (
        f"Conversation History:\n{history_block}\n\n"
        f"PDF Excerpts:\n{context_block}\n\n"
        f"Current Question: {question}\n"
        f"Response Language: {language_directive}\n\n"
        "Respond naturally in the specified Response Language following the system rules."
    )


def _run_grounded_interaction(
    prompt: str, system_instruction: str, valid_pages: set[int]
) -> dict:
    """Call Gemini with structured GroundedAnswer output and validate source_pages."""
    client = get_genai_client()
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL

    try:
        interaction = client.interactions.create(
            model=model_name,
            input=prompt,
            system_instruction=system_instruction,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": GroundedAnswer.model_json_schema(),
            },
            store=False,
            timeout=25.0,
        )
    except Exception as exc:
        raise LLMUnavailableError(
            "The LLM service is currently unavailable. Check your GEMINI_API_KEY, "
            "internet connection, or try again in a moment."
        ) from exc

    if not interaction.output_text:
        raise LLMUnavailableError("The LLM returned an empty response.")

    try:
        parsed = GroundedAnswer.model_validate_json(interaction.output_text)
    except ValidationError as exc:
        raise LLMUnavailableError(
            "The LLM returned an unexpected response format. Please try again."
        ) from exc

    if parsed.answer_source in ("outside_document", "not_found"):
        source_pages = []
    else:
        source_pages = sorted(
            {page for page in parsed.source_pages if page in valid_pages}
        )

    return {
        "answer": parsed.answer,
        "source_pages": source_pages,
        "answer_source": parsed.answer_source,
    }


def generate_grounded_answer(
    question: str,
    chunks: list[dict],
    language: QuestionLanguage = "english",
    history: list[dict] | None = None,
) -> dict:
    """Send history, retrieved chunks, and the question to Gemini and return answer + citations."""
    if not chunks:
        return {
            "answer": NO_TEXT_MESSAGES.get(language, NO_TEXT_MESSAGES["english"]),
            "source_pages": [],
            "answer_source": "not_found",
        }

    prompt = build_context_prompt(
        question=question, chunks=chunks, language=language, history=history
    )
    valid_pages = {
        chunk["page_number"]
        for chunk in chunks
        if chunk.get("page_number") is not None
    }
    return _run_grounded_interaction(
        prompt=prompt, system_instruction=SYSTEM_INSTRUCTION, valid_pages=valid_pages
    )


SUMMARY_SYSTEM_INSTRUCTION = (
    "You are SourceMate, a helpful PDF research assistant.\n"
    "Write a concise, well-structured summary of the provided PDF using ONLY the "
    "provided PDF pages.\n"
    "Rules:\n"
    "1. Do NOT invent facts or use outside knowledge.\n"
    "2. Cover the main topic, key sections or technologies, and main takeaways in "
    "4 to 6 short bullet points (or a tight paragraph + bullets).\n"
    "3. Cite the supporting [Page N] numbers in source_pages (only pages present in "
    "the provided text) and set answer_source to 'document'.\n"
    "4. Write the summary in the primary language of the PDF."
)

SUGGESTIONS_SYSTEM_INSTRUCTION = (
    "You are SourceMate, a helpful PDF research assistant.\n"
    "Generate 4 concise, insightful suggested questions that a user can ask about "
    "the provided PDF pages.\n"
    "Rules:\n"
    "1. Base every question ONLY on facts/topics explicitly present in the PDF pages.\n"
    "2. Make each question specific, short (under 14 words), and directly answerable from the PDF.\n"
    "3. Write the questions in the primary language of the PDF."
)


class SuggestedQuestions(BaseModel):
    """Structured list of suggested questions grounded in a PDF."""

    questions: list[str] = Field(
        description="List of 3 to 5 short, answerable questions based only on the PDF."
    )


def _build_page_excerpts(
    pages: list[dict], max_total_chars: int
) -> tuple[str, set[int]]:
    """Pack non-empty PDF pages into [Page N] excerpts within max_total_chars."""
    non_empty = [
        p for p in pages if p.get("text") and str(p.get("text")).strip()
    ]
    if not non_empty:
        return "", set()

    per_page_cap = max(350, max_total_chars // len(non_empty))
    excerpts: list[str] = []
    valid_pages: set[int] = set()
    used_chars = 0

    for page in non_empty:
        page_num = int(page["page_number"])
        cleaned = " ".join(str(page["text"]).split())
        snippet = cleaned[:per_page_cap]
        entry = f"[Page {page_num}]\n{snippet}"
        if used_chars + len(entry) > max_total_chars and excerpts:
            break
        excerpts.append(entry)
        valid_pages.add(page_num)
        used_chars += len(entry)

    return "\n\n---\n\n".join(excerpts), valid_pages


def generate_pdf_summary(
    pages: list[dict], filename: str, max_total_chars: int = 36000
) -> dict:
    """Generate a concise, page-cited summary from a single PDF's extracted pages."""
    pages_block, valid_pages = _build_page_excerpts(pages, max_total_chars)
    if not pages_block:
        return {
            "answer": "No readable text was found in this PDF to summarize.",
            "source_pages": [],
            "answer_source": "not_found",
        }

    prompt = (
        f"Document Filename: {filename}\n\n"
        f"PDF Pages:\n{pages_block}\n\n"
        "Provide a concise summary of this PDF using only the pages above, with supporting source_pages."
    )
    return _run_grounded_interaction(
        prompt=prompt,
        system_instruction=SUMMARY_SYSTEM_INSTRUCTION,
        valid_pages=valid_pages,
    )


def generate_suggested_questions(
    pages: list[dict], filename: str, max_total_chars: int = 18000
) -> list[str]:
    """Generate 3 to 5 suggested questions grounded strictly in a PDF's pages."""
    pages_block, _ = _build_page_excerpts(pages, max_total_chars)
    if not pages_block:
        return []

    client = get_genai_client()
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    prompt = (
        f"Document Filename: {filename}\n\n"
        f"PDF Pages:\n{pages_block}\n\n"
        "Generate 4 short, useful questions that are directly answerable from this PDF."
    )

    try:
        interaction = client.interactions.create(
            model=model_name,
            input=prompt,
            system_instruction=SUGGESTIONS_SYSTEM_INSTRUCTION,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": SuggestedQuestions.model_json_schema(),
            },
            store=False,
            timeout=20.0,
        )
    except Exception as exc:
        raise LLMUnavailableError(
            "Could not generate suggested questions right now."
        ) from exc

    if not interaction.output_text:
        raise LLMUnavailableError("The LLM returned an empty suggestions response.")

    try:
        parsed = SuggestedQuestions.model_validate_json(interaction.output_text)
    except ValidationError as exc:
        raise LLMUnavailableError(
            "The LLM returned an unexpected suggestions format."
        ) from exc

    cleaned: list[str] = []
    seen: set[str] = set()
    for q in parsed.questions:
        item = q.strip()
        if item and item.lower() not in seen:
            seen.add(item.lower())
            cleaned.append(item)
        if len(cleaned) >= 5:
            break
    return cleaned
