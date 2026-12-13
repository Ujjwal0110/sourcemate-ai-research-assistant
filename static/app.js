const authScreen = document.getElementById("auth-screen");
const appShell = document.getElementById("app-shell");
const authHeading = document.getElementById("auth-heading");
const authSubheading = document.getElementById("auth-subheading");
const authTabs = document.getElementById("auth-tabs");
const loginTabBtn = document.getElementById("login-tab-btn");
const signupTabBtn = document.getElementById("signup-tab-btn");
const authForm = document.getElementById("auth-form");
const nameFieldWrap = document.getElementById("name-field-wrap");
const emailFieldWrap = document.getElementById("email-field-wrap");
const passwordFieldWrap = document.getElementById("password-field-wrap");
const passwordFieldLabel = passwordFieldWrap.querySelector("label");
const confirmPasswordFieldWrap = document.getElementById("confirm-password-field-wrap");
const authNameInput = document.getElementById("auth-name");
const authEmailInput = document.getElementById("auth-email");
const authPasswordInput = document.getElementById("auth-password");
const authConfirmPasswordInput = document.getElementById("auth-confirm-password");
const togglePasswordBtn = document.getElementById("toggle-password-btn");
const forgotPasswordLinkBtn = document.getElementById("forgot-password-link-btn");
const authSubmitBtn = document.getElementById("auth-submit-btn");
const backToLoginBtn = document.getElementById("back-to-login-btn");
const authStatus = document.getElementById("auth-status");
const resendVerificationWrap = document.getElementById("resend-verification-wrap");
const resendVerificationBtn = document.getElementById("resend-verification-btn");
const verifyHelpRow = document.getElementById("verify-help-row");
const openResendModeBtn = document.getElementById("open-resend-mode-btn");

const sidebar = document.getElementById("sidebar");
const sidebarBackdrop = document.getElementById("sidebar-backdrop");
const openSidebarBtn = document.getElementById("open-sidebar-btn");
const closeSidebarBtn = document.getElementById("close-sidebar-btn");

const currentUserAvatar = document.getElementById("current-user-avatar");
const currentUserName = document.getElementById("current-user-name");
const currentUserEmail = document.getElementById("current-user-email");
const logoutBtn = document.getElementById("logout-btn");

const uploadForm = document.getElementById("upload-form");
const pdfInput = document.getElementById("pdf-input");
const fileDropzone = document.getElementById("file-dropzone");
const fileLabelText = document.getElementById("file-label-text");
const uploadBtn = document.getElementById("upload-btn");
const uploadStatus = document.getElementById("upload-status");
const uploadProgressWrap = document.getElementById("upload-progress-wrap");
const uploadProgressLabel = document.getElementById("upload-progress-label");
const uploadProgressPct = document.getElementById("upload-progress-pct");
const uploadProgressBar = document.getElementById("upload-progress-bar");

const refreshDocsBtn = document.getElementById("refresh-docs-btn");
const docSearchInput = document.getElementById("doc-search-input");
const docsCountBadge = document.getElementById("docs-count-badge");
const documentList = document.getElementById("document-list");
const selectedDocTitle = document.getElementById("selected-doc-title");
const selectedDocMeta = document.getElementById("selected-doc-meta");
const groundedPill = document.getElementById("grounded-pill");
const summarizeBtn = document.getElementById("summarize-btn");
const exportChatBtn = document.getElementById("export-chat-btn");
const shareChatBtn = document.getElementById("share-chat-btn");

const shareModalBackdrop = document.getElementById("share-modal-backdrop");
const closeShareModalBtn = document.getElementById("close-share-modal-btn");
const shareCreateSection = document.getElementById("share-create-section");
const createShareLinkBtn = document.getElementById("create-share-link-btn");
const shareActiveSection = document.getElementById("share-active-section");
const shareLinkInput = document.getElementById("share-link-input");
const copyShareLinkBtn = document.getElementById("copy-share-link-btn");
const openShareLink = document.getElementById("open-share-link");
const revokeShareLinkBtn = document.getElementById("revoke-share-link-btn");
const shareModalStatus = document.getElementById("share-modal-status");

const sharedView = document.getElementById("shared-view");
const sharedDocTitle = document.getElementById("shared-doc-title");
const sharedDocMeta = document.getElementById("shared-doc-meta");
const sharedChatList = document.getElementById("shared-chat-list");

const chatHistoryEl = document.getElementById("chat-history");
const suggestionsBar = document.getElementById("suggestions-bar");
const suggestionsChips = document.getElementById("suggestions-chips");
const askForm = document.getElementById("ask-form");
const questionInput = document.getElementById("question-input");
const askBtn = document.getElementById("ask-btn");
const askStatus = document.getElementById("ask-status");

const themeOptionBtns = document.querySelectorAll(".theme-option-btn");
const THEME_STORAGE_KEY = "sourcemate-theme";
const VALID_THEMES = new Set(["light", "dark", "system"]);
const systemColorSchemeQuery =
  typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-color-scheme: dark)")
    : null;
let currentThemePreference = "light";

let authMode = "login";
let pendingResetToken = "";
let pendingVerificationEmail = "";
let documents = [];
let selectedDocumentId = null;
let currentDocumentChatCount = 0;
let activeShareUrl = null;
const citationPageCache = new Map();

function setStatus(element, message, type = "") {
  element.textContent = message;
  element.className = type ? `status-text ${type}` : "status-text";
}

function setButtonLoading(button, isLoading, loadingText, idleText) {
  button.disabled = isLoading;
  button.innerHTML = "";
  if (isLoading) {
    const spinner = document.createElement("span");
    spinner.className = "btn-spinner";
    spinner.setAttribute("aria-hidden", "true");
    button.appendChild(spinner);
  }
  const label = document.createElement("span");
  label.className = "btn-label";
  label.textContent = isLoading ? loadingText : idleText;
  button.appendChild(label);
}

async function parseJsonSafely(response) {
  try {
    return await response.json();
  } catch {
    return {};
  }
}

function openMobileSidebar() {
  sidebar.classList.add("open");
  sidebarBackdrop.classList.remove("hidden");
}

function closeMobileSidebar() {
  sidebar.classList.remove("open");
  sidebarBackdrop.classList.add("hidden");
}

function getAuthIdleLabel(mode = authMode) {
  if (mode === "signup") return "Create Account";
  if (mode === "forgot") return "Send Reset Link";
  if (mode === "reset") return "Update Password";
  if (mode === "resend") return "Resend Verification Link";
  return "Log In";
}

function getAuthLoadingLabel(mode = authMode) {
  if (mode === "signup") return "Creating account...";
  if (mode === "forgot") return "Sending link...";
  if (mode === "reset") return "Updating password...";
  if (mode === "resend") return "Sending link...";
  return "Logging in...";
}

function setAuthMode(mode) {
  authMode = mode;
  const isLogin = mode === "login";
  const isSignup = mode === "signup";
  const isForgot = mode === "forgot";
  const isReset = mode === "reset";
  const isResend = mode === "resend";

  authTabs.classList.toggle("hidden", isForgot || isReset || isResend);
  loginTabBtn.classList.toggle("active", isLogin);
  signupTabBtn.classList.toggle("active", isSignup);

  nameFieldWrap.classList.toggle("hidden", !isSignup);
  emailFieldWrap.classList.toggle("hidden", isReset);
  passwordFieldWrap.classList.toggle("hidden", isForgot || isResend);
  confirmPasswordFieldWrap.classList.toggle("hidden", !isReset);
  forgotPasswordLinkBtn.classList.toggle("hidden", !isLogin);
  backToLoginBtn.classList.toggle("hidden", !(isForgot || isReset || isResend));
  verifyHelpRow.classList.toggle("hidden", !isLogin);
  resendVerificationWrap.classList.add("hidden");

  authNameInput.required = isSignup;
  authEmailInput.required = !isReset;
  authPasswordInput.required = !(isForgot || isResend);
  authConfirmPasswordInput.required = isReset;

  if (passwordFieldLabel) {
    passwordFieldLabel.textContent = isReset ? "New Password" : "Password";
  }

  if (isSignup) {
    authHeading.textContent = "Create your account";
    authSubheading.textContent = "We will email a verification link before you log in.";
  } else if (isForgot) {
    authHeading.textContent = "Forgot your password?";
    authSubheading.textContent =
      "Enter your email and we will send a time-limited, single-use reset link.";
  } else if (isReset) {
    authHeading.textContent = "Choose a new password";
    authSubheading.textContent =
      "Enter and confirm a new password (at least 8 characters).";
  } else if (isResend) {
    authHeading.textContent = "Verify your email";
    authSubheading.textContent =
      "Enter your signup email to receive a new verification link.";
  } else {
    authHeading.textContent = "Welcome back";
    authSubheading.textContent = "Log in to access your PDFs and chat history.";
  }

  if (isSignup || isReset) {
    authPasswordInput.setAttribute("minlength", "8");
    authPasswordInput.placeholder = "At least 8 characters";
  } else {
    authPasswordInput.removeAttribute("minlength");
    authPasswordInput.placeholder = "Enter your password";
  }

  authPasswordInput.setAttribute(
    "autocomplete",
    isSignup || isReset ? "new-password" : "current-password"
  );
  authSubmitBtn.disabled = false;
  setButtonLoading(authSubmitBtn, false, "", getAuthIdleLabel(mode));
  setStatus(authStatus, "");
}

function showAuthScreen(message = "", messageType = "error") {
  documents = [];
  selectedDocumentId = null;
  activeShareUrl = null;
  closeShareModal();
  citationPageCache.clear();
  docSearchInput.value = "";
  docsCountBadge.textContent = "0";
  clearSelectedDocument();
  documentList.innerHTML = "";
  setStatus(uploadStatus, "");
  setStatus(askStatus, "");
  closeMobileSidebar();
  appShell.classList.add("hidden");
  authScreen.classList.remove("hidden");
  setStatus(authStatus, message, message ? messageType : "");
}

function showAppShell(user) {
  const displayName = user.name || "User";
  currentUserName.textContent = displayName;
  currentUserEmail.textContent = user.email || "";
  currentUserAvatar.textContent = displayName.trim().charAt(0).toUpperCase() || "U";
  authScreen.classList.add("hidden");
  appShell.classList.remove("hidden");
}

function clearSelectedDocument(
  message = "Select a document to view its chat history or ask a new question.",
  showStarters = false
) {
  selectedDocumentId = null;
  currentDocumentChatCount = 0;
  activeShareUrl = null;
  closeShareModal();
  selectedDocTitle.textContent = "No document selected";
  selectedDocMeta.textContent =
    "Upload a PDF or pick one from the left to start asking questions.";
  groundedPill.classList.add("hidden");
  summarizeBtn.classList.add("hidden");
  summarizeBtn.disabled = true;
  setButtonLoading(exportChatBtn, false, "", "Download chat");
  setButtonLoading(shareChatBtn, false, "", "Share chat");
  updateExportButtonState();
  suggestionsBar.classList.add("hidden");
  suggestionsChips.innerHTML = "";
  questionInput.disabled = true;
  askBtn.disabled = true;
  renderEmptyChatState(message, showStarters);
}

function updateExportButtonState() {
  if (selectedDocumentId === null) {
    exportChatBtn.classList.add("hidden");
    exportChatBtn.disabled = true;
    exportChatBtn.removeAttribute("title");
    shareChatBtn.classList.add("hidden");
    shareChatBtn.disabled = true;
    shareChatBtn.classList.remove("share-active");
    shareChatBtn.removeAttribute("title");
    return;
  }
  exportChatBtn.classList.remove("hidden");
  shareChatBtn.classList.remove("hidden");
  const hasChats = currentDocumentChatCount > 0;
  exportChatBtn.disabled = !hasChats;
  exportChatBtn.title = hasChats
    ? "Download this document's chat history as a TXT file"
    : "Ask a question or summarize first to download chat";

  shareChatBtn.disabled = !hasChats;
  shareChatBtn.classList.toggle("share-active", Boolean(activeShareUrl));
  const labelSpan = shareChatBtn.querySelector(".btn-label");
  if (labelSpan) {
    labelSpan.textContent = activeShareUrl ? "Share chat • Active" : "Share chat";
  }
  shareChatBtn.title = hasChats
    ? "Create or manage a revocable read-only share link for this chat"
    : "Ask a question or summarize first to share chat";
}

function renderShareModalState() {
  if (activeShareUrl) {
    shareCreateSection.classList.add("hidden");
    shareActiveSection.classList.remove("hidden");
    shareLinkInput.value = activeShareUrl;
    openShareLink.href = activeShareUrl;
  } else {
    shareActiveSection.classList.add("hidden");
    shareCreateSection.classList.remove("hidden");
    shareLinkInput.value = "";
    openShareLink.href = "#";
  }
}

function closeShareModal() {
  shareModalBackdrop.classList.add("hidden");
  setStatus(shareModalStatus, "");
}

function extractExportFilename(contentDisposition, docId) {
  if (contentDisposition) {
    const utf8Match = contentDisposition.match(/filename\*=UTF-8''([^;]+)/i);
    if (utf8Match && utf8Match[1]) {
      try {
        return decodeURIComponent(utf8Match[1].trim());
      } catch {
        // Fallback below if malformed percent encoding
      }
    }
    const asciiMatch = contentDisposition.match(/filename="([^"]+)"/i);
    if (asciiMatch && asciiMatch[1]) {
      return asciiMatch[1].trim();
    }
  }
  const doc = documents.find((item) => item.id === docId);
  const rawStem = doc ? doc.filename.replace(/\.pdf$/i, "") : `document_${docId}`;
  const safeStem = rawStem.replace(/[^A-Za-z0-9._-]+/g, "_").replace(/^[._-]+|[._-]+$/g, "");
  return `${safeStem || `document_${docId}`}_chat.txt`;
}

function setSuggestionChipsDisabled(disabled) {
  suggestionsChips.querySelectorAll(".suggestion-chip").forEach((chip) => {
    chip.disabled = disabled;
  });
}

function renderEmptyChatState(message, showStarters = false) {
  chatHistoryEl.innerHTML = "";
  const emptyEl = document.createElement("div");
  emptyEl.className = "empty-state";
  const p = document.createElement("p");
  p.textContent = message;
  emptyEl.appendChild(p);

  if (showStarters) {
    const promptsWrap = document.createElement("div");
    promptsWrap.className = "starter-prompts";
    [
      "What is this document about?",
      "Summarize the key points",
      "Is document me main topic kya hai?",
    ].forEach((promptText) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "starter-chip";
      chip.textContent = promptText;
      chip.addEventListener("click", () => {
        questionInput.value = promptText;
        askForm.requestSubmit();
      });
      promptsWrap.appendChild(chip);
    });
    emptyEl.appendChild(promptsWrap);
  }

  chatHistoryEl.appendChild(emptyEl);
}

function createTypingTurn() {
  const turn = document.createElement("div");
  turn.className = "chat-turn";
  turn.id = "typing-turn";

  const card = document.createElement("div");
  card.className = "answer-card typing-card";

  const dots = document.createElement("div");
  dots.className = "typing-dots";
  dots.setAttribute("aria-hidden", "true");
  for (let i = 0; i < 3; i += 1) {
    dots.appendChild(document.createElement("span"));
  }

  const label = document.createElement("span");
  label.className = "typing-label";
  label.textContent = "Searching PDF and generating cited answer...";

  card.appendChild(dots);
  card.appendChild(label);
  turn.appendChild(card);
  return turn;
}

async function fetchCitedPage(docId, pageNum) {
  const numericPage = Number(pageNum);
  if (docId === null || docId === undefined || !Number.isFinite(numericPage)) {
    throw new Error("Invalid citation reference.");
  }
  const cacheKey = `${docId}:${numericPage}`;
  if (citationPageCache.has(cacheKey)) {
    return citationPageCache.get(cacheKey);
  }
  const response = await fetch(`/documents/${docId}/pages/${numericPage}`);
  if (response.status === 401) {
    showAuthScreen("Session expired. Please log in again.");
    throw new Error("Session expired.");
  }
  const data = await parseJsonSafely(response);
  if (!response.ok) {
    throw new Error(data.detail || `Failed to load Page ${numericPage}.`);
  }
  citationPageCache.set(cacheKey, data);
  return data;
}

function createChatTurn(chat) {
  const turn = document.createElement("div");
  turn.className = "chat-turn";

  const questionBubble = document.createElement("div");
  questionBubble.className = "question-bubble";
  questionBubble.textContent = chat.question;
  turn.appendChild(questionBubble);

  const answerCard = document.createElement("div");
  answerCard.className = "answer-card";

  const answerAuthor = document.createElement("div");
  answerAuthor.className = "answer-author";
  answerAuthor.textContent = "SourceMate";
  answerCard.appendChild(answerAuthor);

  const answerText = document.createElement("p");
  answerText.className = "answer-text";
  answerText.textContent = chat.answer;
  answerCard.appendChild(answerText);

  const citations = document.createElement("div");
  citations.className = "citations";

  const label = document.createElement("span");
  label.textContent = "Sources:";
  citations.appendChild(label);

  const citationPreview = document.createElement("div");
  citationPreview.className = "citation-preview hidden";
  let activeCitationPage = null;

  const docId = chat.document_id ?? selectedDocumentId;
  const citationButtons = new Map();
  const chunksForTurn = Array.isArray(chat.chunks) ? chat.chunks : [];

  function closeCitationPreview() {
    activeCitationPage = null;
    citationPreview.classList.add("hidden");
    citationPreview.innerHTML = "";
    citationButtons.forEach((btn) => {
      btn.classList.remove("active");
      btn.setAttribute("aria-expanded", "false");
    });
  }

  async function openCitationPage(pageNum) {
    if (activeCitationPage === pageNum && !citationPreview.classList.contains("hidden")) {
      closeCitationPreview();
      return;
    }

    activeCitationPage = pageNum;
    citationButtons.forEach((btn, btnPage) => {
      const isCurrent = btnPage === pageNum;
      btn.classList.toggle("active", isCurrent);
      btn.setAttribute("aria-expanded", String(isCurrent));
    });

    citationPreview.classList.remove("hidden");
    citationPreview.innerHTML = "";

    const header = document.createElement("div");
    header.className = "citation-preview-header";

    const title = document.createElement("span");
    title.className = "citation-preview-title";
    title.textContent = `Cited source — Page ${pageNum}`;

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "citation-close-btn";
    closeBtn.textContent = "Close";
    closeBtn.setAttribute("aria-label", `Close Page ${pageNum} citation`);
    closeBtn.addEventListener("click", closeCitationPreview);

    header.appendChild(title);
    header.appendChild(closeBtn);
    citationPreview.appendChild(header);

    const loadingText = document.createElement("p");
    loadingText.className = "citation-status";
    loadingText.textContent = `Loading Page ${pageNum} from PDF...`;
    citationPreview.appendChild(loadingText);

    try {
      const pageData = await fetchCitedPage(docId, pageNum);
      if (activeCitationPage !== pageNum) {
        return;
      }

      loadingText.remove();
      const pageMeta = pageData.page_count
        ? `Page ${pageData.page_number} of ${pageData.page_count}`
        : `Page ${pageData.page_number}`;
      title.textContent = `${pageMeta} • ${pageData.filename}`;

      const matchedChunks = chunksForTurn.filter(
        (chunk) => Number(chunk.page_number) === Number(pageNum) && chunk.text
      );
      const storedPageText = (pageData.text || "").trim();

      if (matchedChunks.length > 0) {
        const excerptLabel = document.createElement("p");
        excerptLabel.className = "citation-section-label";
        excerptLabel.textContent = "Cited passage";
        citationPreview.appendChild(excerptLabel);

        const excerptList = document.createElement("div");
        excerptList.className = "citation-excerpt-list";
        matchedChunks.forEach((chunk) => {
          const excerptBox = document.createElement("div");
          excerptBox.className = "citation-passage";
          excerptBox.textContent = chunk.text.trim();
          excerptList.appendChild(excerptBox);
        });
        citationPreview.appendChild(excerptList);

        const normalizedFull = storedPageText.replace(/\s+/g, " ");
        const normalizedFirst = matchedChunks[0].text.trim().replace(/\s+/g, " ");
        if (storedPageText && normalizedFull !== normalizedFirst) {
          const fullDetails = document.createElement("details");
          fullDetails.className = "citation-full-details";
          const summary = document.createElement("summary");
          summary.textContent = `View full Page ${pageData.page_number} text`;
          fullDetails.appendChild(summary);

          const fullBox = document.createElement("div");
          fullBox.className = "citation-passage";
          fullBox.textContent = storedPageText;
          fullDetails.appendChild(fullBox);
          citationPreview.appendChild(fullDetails);
        }
      } else {
        const pageLabel = document.createElement("p");
        pageLabel.className = "citation-section-label";
        pageLabel.textContent = `Page ${pageData.page_number} passage`;
        citationPreview.appendChild(pageLabel);

        const passageBox = document.createElement("div");
        passageBox.className = "citation-passage";
        passageBox.textContent =
          storedPageText || "(No extractable text found on this page.)";
        citationPreview.appendChild(passageBox);
      }
    } catch (err) {
      if (activeCitationPage !== pageNum) {
        return;
      }
      loadingText.remove();
      const errEl = document.createElement("p");
      errEl.className = "citation-error";
      errEl.textContent =
        err.message === "Failed to fetch"
          ? "Cannot reach server. Make sure uvicorn is running."
          : err.message;
      citationPreview.appendChild(errEl);
    }
  }

  const pages = Array.isArray(chat.source_pages) ? chat.source_pages : [];
  const answerSource = chat.answer_source || "document";
  if (pages.length > 0) {
    pages.forEach((rawPageNum) => {
      const pageNum = Number(rawPageNum);
      if (!Number.isFinite(pageNum)) {
        return;
      }
      const badgeBtn = document.createElement("button");
      badgeBtn.type = "button";
      badgeBtn.className = "page-badge page-citation-btn";
      badgeBtn.textContent = `Page ${pageNum}`;
      badgeBtn.title = `View passage from Page ${pageNum}`;
      badgeBtn.setAttribute("aria-expanded", "false");
      badgeBtn.addEventListener("click", () => openCitationPage(pageNum));
      citationButtons.set(pageNum, badgeBtn);
      citations.appendChild(badgeBtn);
    });
  }

  if (answerSource === "outside_document" || answerSource === "document_and_general") {
    const outsideBadge = document.createElement("span");
    outsideBadge.className = "outside-badge";
    outsideBadge.textContent =
      answerSource === "document_and_general"
        ? "Includes general info outside PDF"
        : "Outside the document (General info)";
    citations.appendChild(outsideBadge);
  } else if (pages.length === 0) {
    const noneText = document.createElement("span");
    noneText.className = "no-citation";
    noneText.textContent = "No matching pages in PDF";
    citations.appendChild(noneText);
  }
  answerCard.appendChild(citations);
  answerCard.appendChild(citationPreview);

  if (Array.isArray(chat.chunks) && chat.chunks.length > 0) {
    const details = document.createElement("details");
    details.className = "chunks-details";

    const summary = document.createElement("summary");
    summary.textContent = `View retrieved excerpts (${chat.chunks.length})`;
    details.appendChild(summary);

    chat.chunks.forEach((chunk) => {
      const snippet = document.createElement("div");
      snippet.className = "chunk-snippet";
      snippet.textContent = `[Page ${chunk.page_number}] ${chunk.text}`;
      details.appendChild(snippet);
    });

    answerCard.appendChild(details);
  }

  if (chat.timings_ms) {
    const t = chat.timings_ms;
    const dbTotal = Math.round((t.db_lookup_ms || 0) + (t.db_save_ms || 0));
    const rewritePart = t.query_rewrite_ms
      ? `Rewrite ${Math.round(t.query_rewrite_ms)}ms • `
      : "";
    const langPart = chat.detected_language ? `${chat.detected_language} • ` : "";
    const timingEl = document.createElement("div");
    timingEl.className = "timing-meta";
    timingEl.textContent =
      `Timing: ${(t.total_ms / 1000).toFixed(2)}s total ` +
      `(${langPart}${rewritePart}DB ${dbTotal}ms • Embed ${Math.round(t.embedding_ms)}ms • ` +
      `Chroma ${Math.round(t.chroma_search_ms)}ms • LLM ${(t.llm_ms / 1000).toFixed(2)}s)`;
    answerCard.appendChild(timingEl);
  }

  const chatId = chat.id ?? chat.chat_id ?? null;
  if (chatId !== null) {
    let currentRating = chat.feedback === "up" || chat.feedback === "down" ? chat.feedback : null;
    let isSavingFeedback = false;

    const feedbackRow = document.createElement("div");
    feedbackRow.className = "feedback-row";

    const feedbackLabel = document.createElement("span");
    feedbackLabel.className = "feedback-label";
    feedbackLabel.textContent = "Helpful?";

    const upBtn = document.createElement("button");
    upBtn.type = "button";
    upBtn.className = "feedback-btn";
    upBtn.textContent = "👍";
    upBtn.title = "Helpful answer";
    upBtn.setAttribute("aria-label", "Thumbs up");

    const downBtn = document.createElement("button");
    downBtn.type = "button";
    downBtn.className = "feedback-btn";
    downBtn.textContent = "👎";
    downBtn.title = "Not helpful";
    downBtn.setAttribute("aria-label", "Thumbs down");

    const feedbackNote = document.createElement("span");
    feedbackNote.className = "feedback-note";

    function renderFeedbackState(note = "", isError = false) {
      upBtn.classList.toggle("active-up", currentRating === "up");
      downBtn.classList.toggle("active-down", currentRating === "down");
      upBtn.setAttribute("aria-pressed", String(currentRating === "up"));
      downBtn.setAttribute("aria-pressed", String(currentRating === "down"));
      upBtn.disabled = isSavingFeedback;
      downBtn.disabled = isSavingFeedback;
      feedbackNote.textContent = note;
      feedbackNote.className = isError ? "feedback-note error" : "feedback-note";
    }

    async function handleFeedbackClick(targetRating) {
      if (isSavingFeedback) {
        return;
      }
      const previousRating = currentRating;
      const nextRating = currentRating === targetRating ? null : targetRating;

      currentRating = nextRating;
      isSavingFeedback = true;
      renderFeedbackState("Saving...");

      try {
        const response = await fetch(`/chats/${chatId}/feedback`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ rating: nextRating }),
        });
        if (response.status === 401) {
          showAuthScreen("Session expired. Please log in again.");
          return;
        }
        const data = await parseJsonSafely(response);
        if (!response.ok) {
          throw new Error(data.detail || "Failed to save feedback.");
        }
        currentRating = data.rating ?? null;
        isSavingFeedback = false;
        renderFeedbackState(currentRating ? "Saved" : "");
      } catch (err) {
        currentRating = previousRating;
        isSavingFeedback = false;
        const msg =
          err.message === "Failed to fetch"
            ? "Cannot reach server."
            : err.message;
        renderFeedbackState(msg, true);
      }
    }

    upBtn.addEventListener("click", () => handleFeedbackClick("up"));
    downBtn.addEventListener("click", () => handleFeedbackClick("down"));

    renderFeedbackState();
    feedbackRow.appendChild(feedbackLabel);
    feedbackRow.appendChild(upBtn);
    feedbackRow.appendChild(downBtn);
    feedbackRow.appendChild(feedbackNote);
    answerCard.appendChild(feedbackRow);
  }

  turn.appendChild(answerCard);
  return turn;
}

function renderDocumentList() {
  documentList.innerHTML = "";
  docsCountBadge.textContent = String(documents.length);

  if (documents.length === 0) {
    const emptyItem = document.createElement("li");
    emptyItem.className = "empty-note";
    emptyItem.textContent = "No PDFs uploaded yet. Upload your first PDF above!";
    documentList.appendChild(emptyItem);
    return;
  }

  const filterTerm = docSearchInput.value.trim().toLowerCase();
  const filteredDocs = filterTerm
    ? documents.filter((doc) => doc.filename.toLowerCase().includes(filterTerm))
    : documents;

  if (filteredDocs.length === 0) {
    const noMatch = document.createElement("li");
    noMatch.className = "empty-note";
    noMatch.textContent = "No matching documents.";
    documentList.appendChild(noMatch);
    return;
  }

  filteredDocs.forEach((doc) => {
    const li = document.createElement("li");
    li.className = "doc-row";

    const button = document.createElement("button");
    button.type = "button";
    button.className =
      doc.id === selectedDocumentId ? "doc-item active" : "doc-item";

    const nameSpan = document.createElement("span");
    nameSpan.className = "doc-name";
    nameSpan.textContent = doc.filename;

    const metaSpan = document.createElement("span");
    metaSpan.className = "doc-meta";
    metaSpan.textContent = `ID #${doc.id} • ${doc.page_count ?? 0} pages`;

    button.appendChild(nameSpan);
    button.appendChild(metaSpan);
    button.addEventListener("click", () => {
      selectDocument(doc.id);
      closeMobileSidebar();
    });

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "delete-doc-btn";
    deleteBtn.textContent = "Delete";
    deleteBtn.title = `Delete ${doc.filename}`;
    deleteBtn.addEventListener("click", () => deleteDocument(doc, deleteBtn));

    li.appendChild(button);
    li.appendChild(deleteBtn);
    documentList.appendChild(li);
  });
}

async function deleteDocument(doc, deleteBtn) {
  const confirmed = window.confirm(
    `Delete "${doc.filename}" (ID #${doc.id}) and its chat history?`
  );
  if (!confirmed) {
    return;
  }

  deleteBtn.disabled = true;
  deleteBtn.textContent = "...";

  try {
    const response = await fetch(`/documents/${doc.id}`, {
      method: "DELETE",
    });
    if (response.status === 401) {
      showAuthScreen("Session expired. Please log in again.");
      return;
    }
    const data = await parseJsonSafely(response);
    if (!response.ok) {
      throw new Error(data.detail || "Failed to delete document.");
    }

    if (selectedDocumentId === doc.id) {
      selectedDocumentId = null;
    }
    setStatus(uploadStatus, `Deleted "${doc.filename}".`, "success");
    await loadDocuments();
  } catch (err) {
    const msg =
      err.message === "Failed to fetch"
        ? "Cannot reach server. Make sure uvicorn is running."
        : err.message;
    setStatus(uploadStatus, msg, "error");
    deleteBtn.disabled = false;
    deleteBtn.textContent = "Delete";
  }
}

async function loadDocuments(autoSelectId = null) {
  documentList.innerHTML = "";
  for (let i = 0; i < 2; i += 1) {
    const skel = document.createElement("li");
    skel.className = "skeleton-card";
    documentList.appendChild(skel);
  }

  try {
    const response = await fetch("/documents");
    if (response.status === 401) {
      showAuthScreen("Session expired. Please log in again.");
      return;
    }
    const data = await parseJsonSafely(response);
    if (!response.ok) {
      throw new Error(data.detail || "Could not load documents.");
    }
    documents = data.documents || [];

    if (documents.length === 0) {
      renderDocumentList();
      clearSelectedDocument("Upload a PDF on the left to start your research session.");
      return;
    }

    if (autoSelectId !== null && documents.some((d) => d.id === autoSelectId)) {
      await selectDocument(autoSelectId);
    } else if (
      selectedDocumentId === null ||
      !documents.some((d) => d.id === selectedDocumentId)
    ) {
      await selectDocument(documents[0].id);
    } else {
      renderDocumentList();
    }
  } catch (err) {
    documentList.innerHTML = "";
    const li = document.createElement("li");
    li.className = "empty-note";
    li.textContent =
      err.message === "Failed to fetch"
        ? "Cannot reach server. Make sure uvicorn is running."
        : err.message;
    documentList.appendChild(li);
  }
}

async function selectDocument(docId) {
  selectedDocumentId = docId;
  const doc = documents.find((item) => item.id === docId);

  if (!doc) {
    clearSelectedDocument("Selected document was not found.");
    renderDocumentList();
    return;
  }

  selectedDocTitle.textContent = doc.filename;
  selectedDocMeta.textContent = `Document ID #${doc.id} • ${doc.page_count ?? 0} pages`;
  currentDocumentChatCount = 0;
  activeShareUrl = null;
  closeShareModal();
  groundedPill.classList.remove("hidden");
  summarizeBtn.classList.remove("hidden");
  setButtonLoading(summarizeBtn, false, "", "Summarize PDF");
  setButtonLoading(exportChatBtn, false, "", "Download chat");
  setButtonLoading(shareChatBtn, false, "", "Share chat");
  updateExportButtonState();
  questionInput.disabled = false;
  askBtn.disabled = false;
  setStatus(askStatus, "");
  renderDocumentList();

  await Promise.all([loadChatHistory(docId), loadSuggestions(docId), loadShareStatus(docId)]);
}

async function loadShareStatus(docId) {
  try {
    const response = await fetch(`/documents/${docId}/share`);
    if (response.status === 401) {
      showAuthScreen("Session expired. Please log in again.");
      return;
    }
    if (selectedDocumentId !== docId) {
      return;
    }
    const data = await parseJsonSafely(response);
    activeShareUrl = response.ok && data.active && data.share_url ? data.share_url : null;
    updateExportButtonState();
    if (!shareModalBackdrop.classList.contains("hidden")) {
      renderShareModalState();
    }
  } catch {
    // Non-blocking; button defaults to creating or checking on click
  }
}

async function loadSuggestions(docId) {
  suggestionsBar.classList.remove("hidden");
  suggestionsChips.innerHTML = "";
  const loadingSpan = document.createElement("span");
  loadingSpan.className = "suggestions-loading";
  loadingSpan.textContent = "Generating suggested questions...";
  suggestionsChips.appendChild(loadingSpan);

  try {
    const response = await fetch(`/documents/${docId}/suggestions`);
    if (response.status === 401) {
      showAuthScreen("Session expired. Please log in again.");
      return;
    }
    if (selectedDocumentId !== docId) {
      return;
    }
    const data = await parseJsonSafely(response);
    if (!response.ok || !Array.isArray(data.questions) || data.questions.length === 0) {
      suggestionsBar.classList.add("hidden");
      suggestionsChips.innerHTML = "";
      return;
    }

    suggestionsChips.innerHTML = "";
    data.questions.forEach((qText) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "suggestion-chip";
      chip.textContent = qText;
      chip.addEventListener("click", () => {
        if (selectedDocumentId !== docId || askBtn.disabled) {
          return;
        }
        questionInput.value = qText;
        askForm.requestSubmit();
      });
      suggestionsChips.appendChild(chip);
    });
  } catch {
    if (selectedDocumentId === docId) {
      suggestionsBar.classList.add("hidden");
      suggestionsChips.innerHTML = "";
    }
  }
}

async function loadChatHistory(docId) {
  chatHistoryEl.innerHTML = "";
  for (let i = 0; i < 2; i += 1) {
    const skel = document.createElement("div");
    skel.className = "skeleton-card";
    chatHistoryEl.appendChild(skel);
  }

  try {
    const response = await fetch(`/documents/${docId}/chats`);
    if (response.status === 401) {
      showAuthScreen("Session expired. Please log in again.");
      return;
    }
    const data = await parseJsonSafely(response);
    if (selectedDocumentId !== docId) {
      return;
    }
    if (!response.ok) {
      throw new Error(data.detail || "Failed to load chat history.");
    }
    const chats = data.chats || [];
    currentDocumentChatCount = chats.length;
    updateExportButtonState();

    chatHistoryEl.innerHTML = "";
    if (chats.length === 0) {
      renderEmptyChatState(
        "No questions asked yet for this PDF. Click a suggested question below or type your own!",
        false
      );
      return;
    }

    chats.forEach((chat) => {
      chatHistoryEl.appendChild(createChatTurn(chat));
    });
    chatHistoryEl.scrollTop = chatHistoryEl.scrollHeight;
  } catch (err) {
    if (selectedDocumentId !== docId) {
      return;
    }
    currentDocumentChatCount = 0;
    updateExportButtonState();
    const msg =
      err.message === "Failed to fetch"
        ? "Cannot reach server. Make sure uvicorn is running."
        : err.message;
    renderEmptyChatState(msg, false);
  }
}

function uploadPdfWithProgress(file) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/documents/upload");

    uploadProgressWrap.classList.remove("hidden");
    uploadProgressBar.classList.remove("indexing");
    uploadProgressBar.style.width = "0%";
    uploadProgressPct.textContent = "0%";
    uploadProgressLabel.textContent = "Uploading PDF...";

    xhr.upload.addEventListener("progress", (event) => {
      if (!event.lengthComputable) {
        return;
      }
      const percent = Math.min(100, Math.round((event.loaded / event.total) * 100));
      uploadProgressBar.style.width = `${percent}%`;
      uploadProgressPct.textContent = `${percent}%`;
      if (percent >= 100) {
        uploadProgressLabel.textContent = "Extracting pages & indexing chunks...";
        uploadProgressBar.classList.add("indexing");
      }
    });

    xhr.addEventListener("load", () => {
      let data = {};
      try {
        data = JSON.parse(xhr.responseText || "{}");
      } catch {
        data = {};
      }
      resolve({ status: xhr.status, ok: xhr.status >= 200 && xhr.status < 300, data });
    });

    xhr.addEventListener("error", () => {
      reject(new Error("Cannot reach server. Make sure uvicorn is running."));
    });

    const formData = new FormData();
    formData.append("file", file);
    xhr.send(formData);
  });
}

loginTabBtn.addEventListener("click", () => {
  pendingResetToken = "";
  setAuthMode("login");
});
signupTabBtn.addEventListener("click", () => {
  pendingResetToken = "";
  setAuthMode("signup");
});
forgotPasswordLinkBtn.addEventListener("click", () => {
  pendingResetToken = "";
  setAuthMode("forgot");
});
openResendModeBtn.addEventListener("click", () => {
  pendingResetToken = "";
  setAuthMode("resend");
});
backToLoginBtn.addEventListener("click", () => {
  pendingResetToken = "";
  authConfirmPasswordInput.value = "";
  setAuthMode("login");
});

resendVerificationBtn.addEventListener("click", async () => {
  const emailToResend = (pendingVerificationEmail || authEmailInput.value || "").trim();
  if (!emailToResend) {
    setAuthMode("resend");
    setStatus(authStatus, "Please enter your email address.", "error");
    return;
  }

  setButtonLoading(
    resendVerificationBtn,
    true,
    "Sending...",
    "Resend verification email"
  );
  try {
    const response = await fetch("/auth/resend-verification", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: emailToResend }),
    });
    const data = await parseJsonSafely(response);
    if (!response.ok) {
      throw new Error(data.detail || "Unable to resend verification email.");
    }
    setStatus(
      authStatus,
      data.message ||
        "If an unverified account exists for that email address, a new verification link has been sent.",
      "success"
    );
  } catch (err) {
    const msg =
      err.message === "Failed to fetch"
        ? "Cannot reach server. Make sure uvicorn is running."
        : err.message;
    setStatus(authStatus, msg, "error");
  } finally {
    setButtonLoading(
      resendVerificationBtn,
      false,
      "",
      "Resend verification email"
    );
  }
});

togglePasswordBtn.addEventListener("click", () => {
  const isHidden = authPasswordInput.type === "password";
  authPasswordInput.type = isHidden ? "text" : "password";
  togglePasswordBtn.textContent = isHidden ? "Hide" : "Show";
  togglePasswordBtn.setAttribute(
    "aria-label",
    isHidden ? "Hide password" : "Show password"
  );
});

authForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const mode = authMode;
  const email = authEmailInput.value.trim();
  const password = authPasswordInput.value;
  const confirmPassword = authConfirmPasswordInput.value;
  const name = authNameInput.value.trim();

  if (mode === "signup" && !name) {
    setStatus(authStatus, "Please enter your name.", "error");
    return;
  }
  if ((mode === "signup" || mode === "reset") && password.length < 8) {
    setStatus(authStatus, "Password must be at least 8 characters long.", "error");
    return;
  }
  if (mode === "reset") {
    if (!pendingResetToken) {
      setStatus(authStatus, "Missing reset token. Please request a new link.", "error");
      return;
    }
    if (password !== confirmPassword) {
      setStatus(authStatus, "Passwords do not match.", "error");
      return;
    }
  }

  setButtonLoading(
    authSubmitBtn,
    true,
    getAuthLoadingLabel(mode),
    getAuthIdleLabel(mode)
  );
  setStatus(authStatus, "");

  try {
    if (mode === "forgot") {
      const response = await fetch("/auth/forgot-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const data = await parseJsonSafely(response);
      if (!response.ok) {
        throw new Error(data.detail || "Unable to request password reset.");
      }
      setStatus(
        authStatus,
        data.message || "If an account exists for that email address, a password reset link has been sent.",
        "success"
      );
      return;
    }

    if (mode === "reset") {
      const response = await fetch("/auth/reset-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token: pendingResetToken,
          new_password: password,
        }),
      });
      const data = await parseJsonSafely(response);
      if (!response.ok) {
        throw new Error(data.detail || "Failed to reset password.");
      }
      pendingResetToken = "";
      authForm.reset();
      authPasswordInput.type = "password";
      togglePasswordBtn.textContent = "Show";
      setAuthMode("login");
      setStatus(
        authStatus,
        data.message || "Password updated successfully. You can now log in.",
        "success"
      );
      return;
    }

    if (mode === "resend") {
      const response = await fetch("/auth/resend-verification", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const data = await parseJsonSafely(response);
      if (!response.ok) {
        throw new Error(data.detail || "Unable to resend verification email.");
      }
      setStatus(
        authStatus,
        data.message ||
          "If an unverified account exists for that email address, a new verification link has been sent.",
        "success"
      );
      return;
    }

    const endpoint = mode === "signup" ? "/auth/signup" : "/auth/login";
    const payload =
      mode === "signup" ? { name, email, password } : { email, password };

    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await parseJsonSafely(response);
    if (!response.ok) {
      if (response.status === 403 && mode === "login") {
        pendingVerificationEmail = email;
        resendVerificationWrap.classList.remove("hidden");
      }
      throw new Error(data.detail || "Authentication failed.");
    }

    if (mode === "signup" && data.verification_required) {
      pendingVerificationEmail = data.email || email;
      authForm.reset();
      authPasswordInput.type = "password";
      togglePasswordBtn.textContent = "Show";
      setAuthMode("login");
      authEmailInput.value = pendingVerificationEmail;
      resendVerificationWrap.classList.remove("hidden");
      setStatus(
        authStatus,
        data.message ||
          "Account created! Please check your email for a verification link before logging in.",
        "success"
      );
      return;
    }

    pendingVerificationEmail = "";
    resendVerificationWrap.classList.add("hidden");
    authForm.reset();
    authPasswordInput.type = "password";
    togglePasswordBtn.textContent = "Show";
    setStatus(authStatus, "");
    showAppShell(data.user);
    await loadDocuments();
  } catch (err) {
    const msg =
      err.message === "Failed to fetch"
        ? "Cannot reach server. Make sure uvicorn is running."
        : err.message;
    setStatus(authStatus, msg, "error");
  } finally {
    if (authMode === mode) {
      setButtonLoading(authSubmitBtn, false, "", getAuthIdleLabel(mode));
    }
  }
});

logoutBtn.addEventListener("click", async () => {
  logoutBtn.disabled = true;
  logoutBtn.textContent = "...";
  try {
    await fetch("/auth/logout", { method: "POST" });
  } finally {
    logoutBtn.disabled = false;
    logoutBtn.textContent = "Logout";
    setAuthMode("login");
    showAuthScreen();
  }
});

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = pdfInput.files[0];
  if (!file) {
    setStatus(uploadStatus, "Please choose a PDF file first.", "error");
    return;
  }

  setButtonLoading(uploadBtn, true, "Uploading...", "Upload & Index PDF");
  setStatus(uploadStatus, "");

  try {
    const result = await uploadPdfWithProgress(file);
    if (result.status === 401) {
      showAuthScreen("Session expired. Please log in again.");
      return;
    }
    if (!result.ok) {
      throw new Error(result.data.detail || "Upload failed.");
    }

    setStatus(
      uploadStatus,
      `Uploaded! (${result.data.page_count} pages, ${result.data.chunks_stored} chunks)`,
      "success"
    );
    uploadForm.reset();
    fileLabelText.textContent = "Click or drop a .pdf file here";
    await loadDocuments(result.data.document_id);
    closeMobileSidebar();
  } catch (err) {
    setStatus(uploadStatus, err.message, "error");
  } finally {
    uploadProgressWrap.classList.add("hidden");
    uploadProgressBar.classList.remove("indexing");
    setButtonLoading(uploadBtn, false, "", "Upload & Index PDF");
  }
});

askForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (selectedDocumentId === null) {
    return;
  }

  const question = questionInput.value.trim();
  if (!question) {
    setStatus(askStatus, "Please enter a question.", "error");
    return;
  }

  const emptyState = chatHistoryEl.querySelector(".empty-state");
  if (emptyState) {
    chatHistoryEl.innerHTML = "";
  }

  const typingTurn = createTypingTurn();
  chatHistoryEl.appendChild(typingTurn);
  chatHistoryEl.scrollTop = chatHistoryEl.scrollHeight;

  questionInput.disabled = true;
  setSuggestionChipsDisabled(true);
  setButtonLoading(askBtn, true, "Thinking...", "Ask");
  setStatus(askStatus, "");

  try {
    const response = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        document_id: selectedDocumentId,
        question,
      }),
    });
    if (response.status === 401) {
      typingTurn.remove();
      showAuthScreen("Session expired. Please log in again.");
      return;
    }
    const data = await parseJsonSafely(response);

    if (!response.ok) {
      throw new Error(data.detail || "Failed to get answer.");
    }

    typingTurn.remove();
    chatHistoryEl.appendChild(createChatTurn(data));
    chatHistoryEl.scrollTop = chatHistoryEl.scrollHeight;
    currentDocumentChatCount += 1;
    updateExportButtonState();
    questionInput.value = "";
    setStatus(askStatus, "");
  } catch (err) {
    typingTurn.remove();
    const msg =
      err.message === "Failed to fetch"
        ? "Cannot reach server. Make sure uvicorn is running."
        : err.message;
    setStatus(askStatus, msg, "error");
  } finally {
    questionInput.disabled = selectedDocumentId === null;
    setSuggestionChipsDisabled(selectedDocumentId === null);
    setButtonLoading(askBtn, false, "", "Ask");
    if (selectedDocumentId !== null) {
      questionInput.focus();
    }
  }
});

summarizeBtn.addEventListener("click", async () => {
  if (selectedDocumentId === null) {
    return;
  }

  const emptyState = chatHistoryEl.querySelector(".empty-state");
  if (emptyState) {
    chatHistoryEl.innerHTML = "";
  }

  const typingTurn = createTypingTurn();
  const typingLabel = typingTurn.querySelector(".typing-label");
  if (typingLabel) {
    typingLabel.textContent = "Summarizing PDF pages and building citations...";
  }
  chatHistoryEl.appendChild(typingTurn);
  chatHistoryEl.scrollTop = chatHistoryEl.scrollHeight;

  setButtonLoading(summarizeBtn, true, "Summarizing...", "Summarize PDF");
  askBtn.disabled = true;
  questionInput.disabled = true;
  setSuggestionChipsDisabled(true);
  setStatus(askStatus, "");

  try {
    const response = await fetch(`/documents/${selectedDocumentId}/summarize`, {
      method: "POST",
    });
    if (response.status === 401) {
      typingTurn.remove();
      showAuthScreen("Session expired. Please log in again.");
      return;
    }
    const data = await parseJsonSafely(response);
    if (!response.ok) {
      throw new Error(data.detail || "Failed to summarize PDF.");
    }

    typingTurn.remove();
    chatHistoryEl.appendChild(createChatTurn(data));
    chatHistoryEl.scrollTop = chatHistoryEl.scrollHeight;
    currentDocumentChatCount += 1;
    updateExportButtonState();
  } catch (err) {
    typingTurn.remove();
    const msg =
      err.message === "Failed to fetch"
        ? "Cannot reach server. Make sure uvicorn is running."
        : err.message;
    setStatus(askStatus, msg, "error");
  } finally {
    setButtonLoading(summarizeBtn, false, "", "Summarize PDF");
    if (selectedDocumentId !== null) {
      askBtn.disabled = false;
      questionInput.disabled = false;
      setSuggestionChipsDisabled(false);
    } else {
      summarizeBtn.disabled = true;
    }
  }
});

exportChatBtn.addEventListener("click", async () => {
  if (selectedDocumentId === null || currentDocumentChatCount === 0) {
    return;
  }

  const targetDocId = selectedDocumentId;
  setButtonLoading(exportChatBtn, true, "Downloading...", "Download chat");
  setStatus(askStatus, "");

  try {
    const response = await fetch(`/documents/${targetDocId}/chats/export`);
    if (response.status === 401) {
      showAuthScreen("Session expired. Please log in again.");
      return;
    }
    if (!response.ok) {
      const data = await parseJsonSafely(response);
      throw new Error(data.detail || "Failed to download chat history.");
    }

    const blob = await response.blob();
    const filename = extractExportFilename(
      response.headers.get("Content-Disposition"),
      targetDocId
    );
    const objectUrl = URL.createObjectURL(blob);
    const downloadLink = document.createElement("a");
    downloadLink.href = objectUrl;
    downloadLink.download = filename;
    document.body.appendChild(downloadLink);
    downloadLink.click();
    downloadLink.remove();
    URL.revokeObjectURL(objectUrl);

    if (selectedDocumentId === targetDocId) {
      setStatus(askStatus, "Chat downloaded as TXT.", "success");
    }
  } catch (err) {
    const msg =
      err.message === "Failed to fetch"
        ? "Cannot reach server. Make sure uvicorn is running."
        : err.message;
    setStatus(askStatus, msg, "error");
  } finally {
    setButtonLoading(exportChatBtn, false, "", "Download chat");
    updateExportButtonState();
  }
});

shareChatBtn.addEventListener("click", async () => {
  if (selectedDocumentId === null || currentDocumentChatCount === 0) {
    return;
  }
  const targetDocId = selectedDocumentId;
  setStatus(shareModalStatus, "");
  renderShareModalState();
  shareModalBackdrop.classList.remove("hidden");
  await loadShareStatus(targetDocId);
});

closeShareModalBtn.addEventListener("click", closeShareModal);
shareModalBackdrop.addEventListener("click", (event) => {
  if (event.target === shareModalBackdrop) {
    closeShareModal();
  }
});

createShareLinkBtn.addEventListener("click", async () => {
  if (selectedDocumentId === null) {
    return;
  }
  const targetDocId = selectedDocumentId;
  setButtonLoading(createShareLinkBtn, true, "Creating link...", "Create Share Link");
  setStatus(shareModalStatus, "");

  try {
    const response = await fetch(`/documents/${targetDocId}/share`, { method: "POST" });
    if (response.status === 401) {
      closeShareModal();
      showAuthScreen("Session expired. Please log in again.");
      return;
    }
    const data = await parseJsonSafely(response);
    if (!response.ok) {
      throw new Error(data.detail || "Failed to create share link.");
    }
    if (selectedDocumentId === targetDocId) {
      activeShareUrl = data.share_url || null;
      renderShareModalState();
      updateExportButtonState();
      setStatus(shareModalStatus, "Read-only share link created.", "success");
    }
  } catch (err) {
    const msg =
      err.message === "Failed to fetch"
        ? "Cannot reach server. Make sure uvicorn is running."
        : err.message;
    setStatus(shareModalStatus, msg, "error");
  } finally {
    setButtonLoading(createShareLinkBtn, false, "", "Create Share Link");
  }
});

copyShareLinkBtn.addEventListener("click", async () => {
  const urlToCopy = shareLinkInput.value.trim();
  if (!urlToCopy) {
    return;
  }
  try {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      await navigator.clipboard.writeText(urlToCopy);
    } else {
      shareLinkInput.select();
      document.execCommand("copy");
    }
    setStatus(shareModalStatus, "Share link copied to clipboard.", "success");
  } catch {
    shareLinkInput.select();
    setStatus(shareModalStatus, "Press Ctrl+C to copy the link above.");
  }
});

revokeShareLinkBtn.addEventListener("click", async () => {
  if (selectedDocumentId === null) {
    return;
  }
  const targetDocId = selectedDocumentId;
  setButtonLoading(revokeShareLinkBtn, true, "Revoking...", "Revoke link");
  setStatus(shareModalStatus, "");

  try {
    const response = await fetch(`/documents/${targetDocId}/share`, { method: "DELETE" });
    if (response.status === 401) {
      closeShareModal();
      showAuthScreen("Session expired. Please log in again.");
      return;
    }
    const data = await parseJsonSafely(response);
    if (!response.ok) {
      throw new Error(data.detail || "Failed to revoke share link.");
    }
    if (selectedDocumentId === targetDocId) {
      activeShareUrl = null;
      renderShareModalState();
      updateExportButtonState();
      setStatus(
        shareModalStatus,
        "Share link revoked. Anyone with the old link can no longer view this chat.",
        "success"
      );
    }
  } catch (err) {
    const msg =
      err.message === "Failed to fetch"
        ? "Cannot reach server. Make sure uvicorn is running."
        : err.message;
    setStatus(shareModalStatus, msg, "error");
  } finally {
    setButtonLoading(revokeShareLinkBtn, false, "", "Revoke link");
  }
});

pdfInput.addEventListener("change", () => {
  const chosen = pdfInput.files[0];
  fileLabelText.textContent = chosen ? chosen.name : "Click or drop a .pdf file here";
});

fileDropzone.addEventListener("dragover", (event) => {
  event.preventDefault();
  fileDropzone.classList.add("drag-over");
});

fileDropzone.addEventListener("dragleave", () => {
  fileDropzone.classList.remove("drag-over");
});

fileDropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  fileDropzone.classList.remove("drag-over");
  if (event.dataTransfer.files.length > 0) {
    pdfInput.files = event.dataTransfer.files;
    fileLabelText.textContent = event.dataTransfer.files[0].name;
  }
});

docSearchInput.addEventListener("input", renderDocumentList);
openSidebarBtn.addEventListener("click", openMobileSidebar);
closeSidebarBtn.addEventListener("click", closeMobileSidebar);
sidebarBackdrop.addEventListener("click", closeMobileSidebar);

function resolveEffectiveTheme(preference) {
  if (preference === "system") {
    return systemColorSchemeQuery && systemColorSchemeQuery.matches ? "dark" : "light";
  }
  return preference === "dark" ? "dark" : "light";
}

function applyTheme(preference) {
  const normalized = VALID_THEMES.has(preference) ? preference : "light";
  currentThemePreference = normalized;
  const effectiveTheme = resolveEffectiveTheme(normalized);

  if (effectiveTheme === "dark") {
    document.documentElement.setAttribute("data-theme", "dark");
  } else {
    document.documentElement.removeAttribute("data-theme");
  }

  themeOptionBtns.forEach((btn) => {
    const isActive = btn.dataset.themeOption === normalized;
    btn.classList.toggle("active", isActive);
    btn.setAttribute("aria-pressed", String(isActive));
  });
}

function initTheme() {
  const savedTheme = localStorage.getItem(THEME_STORAGE_KEY) || "light";
  applyTheme(savedTheme);
}

function handleSystemThemeChange() {
  if (currentThemePreference === "system") {
    applyTheme("system");
  }
}

if (systemColorSchemeQuery) {
  if (typeof systemColorSchemeQuery.addEventListener === "function") {
    systemColorSchemeQuery.addEventListener("change", handleSystemThemeChange);
  } else if (typeof systemColorSchemeQuery.addListener === "function") {
    systemColorSchemeQuery.addListener(handleSystemThemeChange);
  }
}

themeOptionBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const nextTheme = btn.dataset.themeOption;
    if (!VALID_THEMES.has(nextTheme)) {
      return;
    }
    localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
    applyTheme(nextTheme);
  });
});

refreshDocsBtn.addEventListener("click", () => loadDocuments(selectedDocumentId));

function createSharedChatTurn(chat) {
  const turn = document.createElement("div");
  turn.className = "chat-turn";

  const questionBubble = document.createElement("div");
  questionBubble.className = "question-bubble";
  questionBubble.textContent = chat.question || "";
  turn.appendChild(questionBubble);

  const answerCard = document.createElement("div");
  answerCard.className = "answer-card";

  const answerAuthor = document.createElement("div");
  answerAuthor.className = "answer-author";
  answerAuthor.textContent = "SourceMate";
  answerCard.appendChild(answerAuthor);

  const answerText = document.createElement("p");
  answerText.className = "answer-text";
  answerText.textContent = chat.answer || "";
  answerCard.appendChild(answerText);

  const citations = document.createElement("div");
  citations.className = "citations";

  const label = document.createElement("span");
  label.textContent = "Sources:";
  citations.appendChild(label);

  const pages = Array.isArray(chat.source_pages) ? chat.source_pages : [];
  const answerSource = chat.answer_source || "document";
  if (pages.length > 0) {
    pages.forEach((rawPageNum) => {
      const pageNum = Number(rawPageNum);
      if (!Number.isFinite(pageNum)) {
        return;
      }
      const badge = document.createElement("span");
      badge.className = "page-badge";
      badge.textContent = `Page ${pageNum}`;
      citations.appendChild(badge);
    });
  }

  if (answerSource === "outside_document" || answerSource === "document_and_general") {
    const outsideBadge = document.createElement("span");
    outsideBadge.className = "outside-badge";
    outsideBadge.textContent =
      answerSource === "document_and_general"
        ? "Includes general info outside PDF"
        : "Outside the document (General info)";
    citations.appendChild(outsideBadge);
  } else if (pages.length === 0) {
    const noneText = document.createElement("span");
    noneText.className = "no-citation";
    noneText.textContent = "No matching pages in PDF";
    citations.appendChild(noneText);
  }

  answerCard.appendChild(citations);
  turn.appendChild(answerCard);
  return turn;
}

async function initSharedChatView(shareToken) {
  authScreen.classList.add("hidden");
  appShell.classList.add("hidden");
  sharedView.classList.remove("hidden");
  sharedChatList.innerHTML = "";

  const skel = document.createElement("div");
  skel.className = "skeleton-card";
  sharedChatList.appendChild(skel);

  try {
    const response = await fetch(`/api/shared/${encodeURIComponent(shareToken)}`);
    const data = await parseJsonSafely(response);
    sharedChatList.innerHTML = "";

    if (!response.ok) {
      sharedDocTitle.textContent = "Shared Link Unavailable";
      sharedDocMeta.textContent = "Read-only shared conversation";
      const emptyEl = document.createElement("div");
      emptyEl.className = "empty-state";
      const p = document.createElement("p");
      p.textContent =
        data.detail || "This shared chat link is invalid or has been revoked.";
      emptyEl.appendChild(p);
      sharedChatList.appendChild(emptyEl);
      return;
    }

    sharedDocTitle.textContent = data.title || "Shared Conversation";
    const chats = Array.isArray(data.chats) ? data.chats : [];
    sharedDocMeta.textContent = `${chats.length} message${chats.length === 1 ? "" : "s"} • Read-only snapshot`;

    if (chats.length === 0) {
      const emptyEl = document.createElement("div");
      emptyEl.className = "empty-state";
      const p = document.createElement("p");
      p.textContent = "This shared conversation has no messages yet.";
      emptyEl.appendChild(p);
      sharedChatList.appendChild(emptyEl);
      return;
    }

    chats.forEach((chat) => {
      sharedChatList.appendChild(createSharedChatTurn(chat));
    });
  } catch {
    sharedChatList.innerHTML = "";
    sharedDocTitle.textContent = "Shared Link Unavailable";
    sharedDocMeta.textContent = "Could not load shared conversation";
    const emptyEl = document.createElement("div");
    emptyEl.className = "empty-state";
    const p = document.createElement("p");
    p.textContent = "Cannot reach server. Make sure uvicorn is running.";
    emptyEl.appendChild(p);
    sharedChatList.appendChild(emptyEl);
  }
}

async function initApp() {
  initTheme();
  const pathMatch = window.location.pathname.match(/^\/shared\/([^/]+)$/);
  const urlParams = new URLSearchParams(window.location.search);
  const shareToken = (
    (pathMatch && pathMatch[1] ? decodeURIComponent(pathMatch[1]) : "") ||
    urlParams.get("share") ||
    ""
  ).trim();
  if (shareToken) {
    await initSharedChatView(shareToken);
    return;
  }

  const verifyToken = (urlParams.get("verify_token") || "").trim();
  if (verifyToken) {
    if (window.history && typeof window.history.replaceState === "function") {
      const cleanUrl = window.location.pathname + window.location.hash;
      window.history.replaceState({}, document.title, cleanUrl);
    }
    setAuthMode("login");
    showAuthScreen("Verifying your email address...", "success");
    try {
      const res = await fetch("/auth/verify-email", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: verifyToken }),
      });
      const data = await parseJsonSafely(res);
      if (!res.ok) {
        setStatus(
          authStatus,
          data.detail || "This email verification link is invalid or has expired.",
          "error"
        );
      } else {
        setStatus(
          authStatus,
          data.message || "Email verified successfully! You can now log in.",
          "success"
        );
      }
    } catch {
      setStatus(authStatus, "Cannot reach server. Make sure uvicorn is running.", "error");
    }
    return;
  }

  const resetToken = (urlParams.get("reset_token") || "").trim();
  if (resetToken) {
    pendingResetToken = resetToken;
    if (window.history && typeof window.history.replaceState === "function") {
      const cleanUrl = window.location.pathname + window.location.hash;
      window.history.replaceState({}, document.title, cleanUrl);
    }
    setAuthMode("reset");
    showAuthScreen();
    try {
      const res = await fetch(
        `/auth/reset-password/validate?token=${encodeURIComponent(resetToken)}`
      );
      const data = await parseJsonSafely(res);
      if (!res.ok || !data.valid) {
        authSubmitBtn.disabled = true;
        setStatus(
          authStatus,
          "This password reset link is invalid or has expired. Please request a new one.",
          "error"
        );
      }
    } catch {
      setStatus(authStatus, "Cannot reach server. Make sure uvicorn is running.", "error");
    }
    return;
  }

  setAuthMode("login");
  try {
    const response = await fetch("/auth/me");
    if (!response.ok) {
      showAuthScreen();
      return;
    }
    const data = await parseJsonSafely(response);
    if (!data.user) {
      showAuthScreen();
      return;
    }
    showAppShell(data.user);
    await loadDocuments();
  } catch {
    showAuthScreen("Cannot reach server. Make sure uvicorn is running.");
  }
}

initApp();
