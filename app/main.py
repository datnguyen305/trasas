from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import create_db_and_tables, get_db
from app.ingestion import import_all_documents
from app.models import Conversation, Document, Message, MessageCitation
from app.openai_service import get_openai_service
from app.retrieval import build_context, citation_rows, retrieve_sources
from app.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    DocumentOut,
    ImportResponse,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    create_db_and_tables()
    yield


app = FastAPI(title="Legal QA Chatbot API", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Legal QA Chatbot</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f6f7f9;
      --panel: #ffffff;
      --text: #1f2933;
      --muted: #667085;
      --border: #d7dde5;
      --accent: #155eef;
      --accent-dark: #004eeb;
      --danger: #b42318;
      --source: #f0f6ff;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      min-height: 100vh;
      font-family: Arial, Helvetica, sans-serif;
      background: var(--bg);
      color: var(--text);
    }

    .shell {
      display: grid;
      grid-template-columns: 280px minmax(0, 1fr);
      min-height: 100vh;
    }

    aside {
      border-right: 1px solid var(--border);
      background: var(--panel);
      padding: 20px;
    }

    main {
      display: flex;
      flex-direction: column;
      min-height: 100vh;
    }

    h1 {
      margin: 0 0 8px;
      font-size: 22px;
      line-height: 1.2;
    }

    .hint {
      margin: 0 0 20px;
      color: var(--muted);
      font-size: 14px;
      line-height: 1.45;
    }

    .toolbar {
      display: flex;
      gap: 10px;
      align-items: center;
      flex-wrap: wrap;
      padding: 18px 22px;
      border-bottom: 1px solid var(--border);
      background: var(--panel);
    }

    button {
      border: 1px solid var(--accent);
      background: var(--accent);
      color: #fff;
      border-radius: 6px;
      padding: 10px 14px;
      font-size: 14px;
      cursor: pointer;
    }

    button.secondary {
      background: #fff;
      color: var(--accent);
    }

    button:disabled {
      opacity: 0.6;
      cursor: wait;
    }

    .status {
      min-height: 20px;
      color: var(--muted);
      font-size: 14px;
    }

    .status.error { color: var(--danger); }

    .chat {
      flex: 1;
      overflow-y: auto;
      padding: 22px;
    }

    .message {
      width: min(860px, 100%);
      margin: 0 auto 14px;
      padding: 14px 16px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--panel);
      line-height: 1.5;
      white-space: pre-wrap;
    }

    .message.user {
      border-color: #b9cdfd;
      background: #f7faff;
    }

    .label {
      display: block;
      margin-bottom: 6px;
      color: var(--muted);
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
    }

    .citations {
      margin-top: 12px;
      display: grid;
      gap: 8px;
    }

    .citation {
      padding: 10px;
      border: 1px solid #c9ddff;
      border-radius: 6px;
      background: var(--source);
      white-space: normal;
    }

    .citation strong {
      display: block;
      margin-bottom: 4px;
      font-size: 13px;
    }

    .citation p {
      margin: 0;
      color: var(--muted);
      font-size: 13px;
      line-height: 1.45;
    }

    form {
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 10px;
      padding: 18px 22px;
      border-top: 1px solid var(--border);
      background: var(--panel);
    }

    textarea {
      width: 100%;
      min-height: 52px;
      max-height: 180px;
      resize: vertical;
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 12px;
      font: inherit;
      line-height: 1.4;
    }

    .meta {
      display: grid;
      gap: 10px;
      margin-top: 18px;
      color: var(--muted);
      font-size: 13px;
      line-height: 1.4;
    }

    .pill {
      display: inline-flex;
      align-items: center;
      min-height: 28px;
      padding: 4px 8px;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: #fff;
      color: var(--muted);
      font-size: 13px;
    }

    @media (max-width: 760px) {
      .shell { grid-template-columns: 1fr; }
      aside { border-right: 0; border-bottom: 1px solid var(--border); }
      main { min-height: 70vh; }
      form { grid-template-columns: 1fr; }
      form button { width: 100%; }
    }
  </style>
</head>
<body>
  <div class="shell">
    <aside>
      <h1>Legal QA Chatbot</h1>
      <p class="hint">Ask questions against the imported legal document corpus. Answers include source excerpts.</p>
      <button id="importBtn" type="button">Import documents</button>
      <div class="meta">
        <span class="pill" id="conversationPill">No conversation yet</span>
        <span class="pill"><a href="/docs">API docs</a></span>
      </div>
    </aside>

    <main>
      <div class="toolbar">
        <button id="newBtn" class="secondary" type="button">New conversation</button>
        <div id="status" class="status">Ready</div>
      </div>

      <section id="chat" class="chat">
        <div class="message">
          <span class="label">Assistant</span>
          Import the documents first, then ask a legal question.
        </div>
      </section>

      <form id="chatForm">
        <textarea id="question" placeholder="Type your legal question..." required></textarea>
        <button id="sendBtn" type="submit">Send</button>
      </form>
    </main>
  </div>

  <script>
    const chat = document.getElementById("chat");
    const form = document.getElementById("chatForm");
    const question = document.getElementById("question");
    const statusEl = document.getElementById("status");
    const sendBtn = document.getElementById("sendBtn");
    const importBtn = document.getElementById("importBtn");
    const newBtn = document.getElementById("newBtn");
    const conversationPill = document.getElementById("conversationPill");
    let conversationId = null;

    function setStatus(text, isError = false) {
      statusEl.textContent = text;
      statusEl.classList.toggle("error", isError);
    }

    function escapeHtml(value) {
      return value
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
    }

    function addMessage(role, content, citations = []) {
      const node = document.createElement("div");
      node.className = `message ${role === "user" ? "user" : "assistant"}`;
      const citationHtml = citations.length
        ? `<div class="citations">${citations.map((item) => {
            const location = [item.page_number ? `Page ${item.page_number}` : "", item.section_ref || ""]
              .filter(Boolean)
              .join(" - ");
            return `<div class="citation">
              <strong>${escapeHtml(item.source_label)}${location ? ` (${escapeHtml(location)})` : ""}</strong>
              <p>${escapeHtml(item.excerpt)}</p>
            </div>`;
          }).join("")}</div>`
        : "";
      node.innerHTML = `<span class="label">${role === "user" ? "You" : "Assistant"}</span>${escapeHtml(content)}${citationHtml}`;
      chat.appendChild(node);
      chat.scrollTop = chat.scrollHeight;
    }

    function setBusy(isBusy) {
      sendBtn.disabled = isBusy;
      importBtn.disabled = isBusy;
    }

    function updateConversationPill() {
      conversationPill.textContent = conversationId ? `Conversation ${conversationId}` : "No conversation yet";
    }

    importBtn.addEventListener("click", async () => {
      setBusy(true);
      setStatus("Importing documents...");
      try {
        const response = await fetch("/admin/import-documents", { method: "POST" });
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Import failed");
        setStatus(`Import done: ${data.imported} imported, ${data.skipped} skipped, ${data.failed} failed`);
      } catch (error) {
        setStatus(error.message, true);
      } finally {
        setBusy(false);
      }
    });

    newBtn.addEventListener("click", () => {
      conversationId = null;
      updateConversationPill();
      chat.innerHTML = `<div class="message"><span class="label">Assistant</span>Started a new conversation.</div>`;
      question.focus();
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const text = question.value.trim();
      if (!text) return;
      question.value = "";
      addMessage("user", text);
      setBusy(true);
      setStatus("Thinking...");

      try {
        const response = await fetch("/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question: text, conversation_id: conversationId }),
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Chat request failed");
        conversationId = data.conversation_id;
        updateConversationPill();
        addMessage("assistant", data.answer, data.citations || []);
        setStatus("Ready");
      } catch (error) {
        setStatus(error.message, true);
        addMessage("assistant", error.message);
      } finally {
        setBusy(false);
        question.focus();
      }
    });
  </script>
</body>
</html>
"""


@app.post("/admin/import-documents", response_model=ImportResponse)
def import_documents(db: Session = Depends(get_db)) -> ImportResponse:
    imported, skipped, failed, documents = import_all_documents(db)
    return ImportResponse(imported=imported, skipped=skipped, failed=failed, documents=documents)


@app.get("/documents", response_model=list[DocumentOut])
def list_documents(db: Session = Depends(get_db)) -> list[Document]:
    return list(db.scalars(select(Document).order_by(Document.created_at.desc())).all())


@app.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(document_id: int, db: Session = Depends(get_db)) -> Document:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@app.post("/conversations", response_model=ConversationOut)
def create_conversation(payload: ConversationCreate, db: Session = Depends(get_db)) -> Conversation:
    conversation = Conversation(title=payload.title, doc_metadata=payload.metadata)
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


@app.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: int, db: Session = Depends(get_db)) -> ConversationDetail:
    conversation = db.scalar(
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .options(selectinload(Conversation.messages).selectinload(Message.citations))
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ConversationDetail(conversation=conversation, messages=conversation.messages)


@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    conversation = db.get(Conversation, payload.conversation_id) if payload.conversation_id else None
    if payload.conversation_id and conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if conversation is None:
        conversation = Conversation(title=payload.question[:120], doc_metadata={})
        db.add(conversation)
        db.flush()

    user_message = Message(conversation_id=conversation.id, role="user", content=payload.question)
    db.add(user_message)
    db.flush()

    openai_service = get_openai_service()
    sources = retrieve_sources(db, payload.question)
    if not sources:
        answer = "The provided legal corpus does not contain enough information to answer this question."
    else:
        answer = openai_service.answer_question(payload.question, build_context(sources))

    assistant_message = Message(conversation_id=conversation.id, role="assistant", content=answer)
    db.add(assistant_message)
    db.flush()

    citations = citation_rows(assistant_message.id, sources)
    db.add_all(citations)
    db.commit()

    saved_citations = db.scalars(
        select(MessageCitation)
        .where(MessageCitation.message_id == assistant_message.id)
        .order_by(MessageCitation.id)
    ).all()
    return ChatResponse(conversation_id=conversation.id, answer=answer, citations=list(saved_citations))
