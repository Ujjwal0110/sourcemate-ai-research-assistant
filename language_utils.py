import re
from typing import Literal

QuestionLanguage = Literal["hindi", "hinglish", "english"]

# Unambiguous Roman-script Hindi / Hinglish words
STRONG_HINGLISH_WORDS = {
    "kya",
    "kaise",
    "kaisa",
    "kaisi",
    "kahan",
    "kaha",
    "kab",
    "kaun",
    "kon",
    "kyu",
    "kyon",
    "kyunki",
    "kitna",
    "kitne",
    "kitni",
    "kis",
    "kisko",
    "kisme",
    "kisne",
    "kiska",
    "kiski",
    "kaunsa",
    "kaunsi",
    "konsa",
    "konsi",
    "hai",
    "hain",
    "tha",
    "thi",
    "hoga",
    "hogi",
    "honge",
    "hua",
    "hui",
    "hue",
    "bata",
    "batao",
    "bataiye",
    "btana",
    "btao",
    "samjhao",
    "samjha",
    "samjho",
    "likha",
    "likhi",
    "likhe",
    "diya",
    "diye",
    "kiya",
    "kiye",
    "karna",
    "karo",
    "krna",
    "kro",
    "karta",
    "karti",
    "karte",
    "krta",
    "krti",
    "krte",
    "raha",
    "rahi",
    "rahe",
    "rha",
    "rhi",
    "rhe",
    "hota",
    "hoti",
    "hote",
    "chahiye",
    "sakta",
    "sakti",
    "sakte",
    "skta",
    "skti",
    "skte",
    "mera",
    "meri",
    "mere",
    "apna",
    "apni",
    "apne",
    "aap",
    "tum",
    "hum",
    "bhai",
    "yaar",
    "yeh",
    "woh",
    "isme",
    "usme",
    "jisme",
    "iske",
    "uske",
    "jiske",
    "ispe",
    "baare",
    "bare",
    "wala",
    "wali",
    "wale",
    "nahi",
    "nhi",
    "mein",
    "aur",
    "lekin",
    "phir",
    "abhi",
    "sirf",
    "kuch",
    "kuchh",
    "koi",
    "kaam",
    "padh",
    "dekho",
    "dekh",
    "mila",
    "mile",
    "mili",
    "gaya",
    "gayi",
    "gaye",
}

# Short particles that count when 2+ appear together
WEAK_HINGLISH_WORDS = {
    "me",
    "ye",
    "wo",
    "ho",
    "pe",
    "par",
    "se",
    "ko",
    "ka",
    "ki",
    "ke",
    "na",
    "ya",
    "toh",
    "bhi",
    "sab",
    "sb",
    "bas",
    "fir",
    "kar",
    "kr",
    "di",
}

HINGLISH_TO_ENGLISH_MAP = {
    "kya": "what",
    "kaise": "how",
    "kaisa": "how",
    "kaisi": "how",
    "kahan": "where",
    "kaha": "where",
    "kab": "when",
    "kaun": "who",
    "kon": "who",
    "kisne": "who",
    "kisko": "whom",
    "kaunsa": "which",
    "kaunsi": "which",
    "konsa": "which",
    "konsi": "which",
    "kyu": "why",
    "kyon": "why",
    "kitna": "how much",
    "kitne": "how many",
    "kitni": "how many",
    "batao": "explain",
    "bataiye": "explain",
    "btao": "explain",
    "samjhao": "explain",
    "likha": "written",
    "kaam": "work",
    "nahi": "not",
    "nhi": "not",
    "aur": "and",
    "ya": "or",
    "baare": "about",
    "bare": "about",
}

HINGLISH_STOPWORDS = {
    "hai",
    "hain",
    "h",
    "ho",
    "tha",
    "thi",
    "hua",
    "hui",
    "hue",
    "hota",
    "hoti",
    "hote",
    "raha",
    "rahi",
    "rahe",
    "rha",
    "rhi",
    "rhe",
    "me",
    "mein",
    "pe",
    "par",
    "se",
    "ko",
    "ka",
    "ki",
    "ke",
    "ye",
    "yeh",
    "wo",
    "woh",
    "isme",
    "usme",
    "iske",
    "ispe",
    "bhai",
    "yaar",
    "kar",
    "kr",
    "karo",
    "kro",
    "karna",
    "krna",
    "karta",
    "karti",
    "karte",
    "krta",
    "kiya",
    "kiye",
    "diya",
    "bhi",
    "toh",
    "bas",
}


EXPLICIT_HINGLISH_PATTERNS = (
    re.compile(r"\b(?:in|to|into)\s+hinglish\b", re.IGNORECASE),
    re.compile(r"\bhinglish\s+(?:me|mein|mai|main|only|please|pls|plz)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:roman\s+hindi|hindi\s+in\s+(?:roman|english|latin)\s+script|in\s+roman\s+script)\b",
        re.IGNORECASE,
    ),
)

EXPLICIT_HINDI_PATTERNS = (
    re.compile(
        r"\b(?:translate|answer|reply|respond|explain|summarize|summarise|write|state|convert|give|output|show|tell|repeat)\b"
        r"[^?!.\n]{0,80}\b(?:in|to|into)\s+(?:pure\s+|simple\s+|shuddh\s+)?(?:hindi|devanagari(?:\s+script)?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:^|[?!.,;:]\s*)(?:in|to|into)\s+(?:pure\s+|simple\s+|shuddh\s+)?(?:hindi|devanagari(?:\s+script)?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:in|to|into)\s+(?:pure\s+|simple\s+|shuddh\s+)?hindi\s+(?:only|please|pls|plz|script|language)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:pure\s+|simple\s+|shuddh\s+)?hindi\s+(?:me|mein|mai|main|only|translation|script)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bdevanagari\s+(?:me|mein|mai|main|script)\b", re.IGNORECASE),
    re.compile(r"(?:हिंदी|हिन्दी)\s*में"),
)

EXPLICIT_ENGLISH_PATTERNS = (
    re.compile(
        r"\b(?:translate|answer|reply|respond|explain|summarize|summarise|write|state|convert|give|output|show|tell|repeat)\b"
        r"[^?!.\n]{0,80}\b(?:in|to|into)\s+english\b",
        re.IGNORECASE,
    ),
    re.compile(r"(?:^|[?!.,;:]\s*)(?:in|to|into)\s+english\b", re.IGNORECASE),
    re.compile(r"\b(?:in|to|into)\s+english\s+(?:only|please|pls|plz|language)\b", re.IGNORECASE),
    re.compile(r"\benglish\s+(?:me|mein|mai|main|only|translation)\b", re.IGNORECASE),
    re.compile(r"(?:अंग्रेज़ी|अंग्रेजी|इंग्लिश)\s*में"),
)


def detect_explicit_response_language(question: str) -> QuestionLanguage | None:
    """Return an explicit response language override requested by the user, if any."""
    text = question.strip()
    if not text:
        return None

    # Check Hinglish first so phrases like 'Roman Hindi' don't match Devanagari Hindi.
    if any(pattern.search(text) for pattern in EXPLICIT_HINGLISH_PATTERNS):
        return "hinglish"
    if any(pattern.search(text) for pattern in EXPLICIT_HINDI_PATTERNS):
        return "hindi"
    if any(pattern.search(text) for pattern in EXPLICIT_ENGLISH_PATTERNS):
        return "english"
    return None


def detect_question_language(question: str) -> QuestionLanguage:
    """Detect whether the question itself is written in Hindi, Roman Hinglish, or English."""
    if any("\u0900" <= ch <= "\u097f" for ch in question):
        return "hindi"

    tokens = re.findall(r"[a-zA-Z]+", question.lower())
    strong_hits = sum(1 for tok in tokens if tok in STRONG_HINGLISH_WORDS)
    if strong_hits >= 1:
        return "hinglish"

    weak_hits = sum(1 for tok in tokens if tok in WEAK_HINGLISH_WORDS)
    if weak_hits >= 2:
        return "hinglish"

    return "english"


def resolve_response_language(question: str) -> QuestionLanguage:
    """Honor explicit language instructions first; otherwise match the question's style."""
    explicit = detect_explicit_response_language(question)
    if explicit is not None:
        return explicit
    return detect_question_language(question)


def normalize_hinglish_locally(question: str) -> str:
    """Fallback local Hinglish-to-English keyword normalizer for vector search."""
    tokens = re.findall(r"[a-zA-Z0-9_.-]+", question)
    normalized: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low in HINGLISH_STOPWORDS:
            continue
        normalized.append(HINGLISH_TO_ENGLISH_MAP.get(low, tok))
    return " ".join(normalized) or question


FOLLOWUP_MARKERS = {
    "it",
    "its",
    "they",
    "them",
    "their",
    "this",
    "that",
    "these",
    "those",
    "above",
    "previous",
    "more",
    "elaborate",
    "explain",
    "why",
    "how",
    "same",
    "such",
    "woh",
    "wo",
    "ye",
    "yeh",
    "iska",
    "iske",
    "iski",
    "uska",
    "uske",
    "uski",
    "unke",
    "unki",
    "aur",
    "यह",
    "वह",
    "इसका",
    "इसके",
    "उसका",
    "उसके",
    "उनका",
    "और",
    "क्यों",
    "कैसे",
}


def looks_like_followup(question: str) -> bool:
    """Return True if the question likely refers to prior conversation turns."""
    words = re.findall(r"[\w\u0900-\u097f]+", question.lower())
    if len(words) <= 7:
        return True
    return any(word in FOLLOWUP_MARKERS for word in words)
