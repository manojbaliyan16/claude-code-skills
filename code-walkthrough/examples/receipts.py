"""Scenario for a web app (FastAPI and Gradio): load, open the page, upload a PDF, ask, then ask a follow-up."""
import time

import httpx

CONFIG = {
    "title": "Receipts: from python app.py to the highlighted answer",
    "command": "python app.py",
    "entry": "app.py",
    "numbering": "comments",
    "out": "docs/call_walkthrough.html",
    # Show what went into each function and came out. The run uses only made-up test data.
    "values": True,
    # A temporary database, a spare port, and no public link.
    "env": {"CHAT_DB_DIR": "{tmp}/db", "GRADIO_SERVER_PORT": "7911", "SHARE": "0", "TRACE": "0",
            "GRADIO_ANALYTICS_ENABLED": "False"},
    "exclude": ["howitworks"],
    "include": ["app.py:Question"],
    "services": [
        {"name": "Language model", "short": "LLM", "sub": "stand-in in this run", "colour": "#c2185b",
         "path": "langchain_core/language_models/", "functions": ["invoke", "stream"], "returns": ["invoke", "stream"],
         "note": "A stand-in answered in this run. With your key, this call goes to the real model."},
        {"name": "Chroma database", "short": "DB", "sub": "vector store", "colour": "#00695c",
         "path": "langchain_chroma/", "functions": ["add_texts", "get", "delete", "similarity_search_with_score"],
         "returns": ["get", "similarity_search_with_score"], "note": "A temporary database was used in this run."},
    ],
    "triggers": {"app.py:session": ["web/app.js", r'api\("/api/session"'],
                 "app.py:list_documents": ["web/app.js", r'api\("/api/documents"\)'],
                 "app.py:upload": ["web/app.js", r'api\("/api/documents", \{ method: "POST"'],
                 "app.py:page": ["web/app.js", r"/api/page\?"],
                 "app.py:ask": ["web/app.js", r'fetch\("/api/ask"']},
    "stages": [["1. Loading the files", None], ["Start the program", "app.py:__main__"], ["2. Open the page", "app.py:home"],
               ["3. Upload a PDF", "app.py:upload"], ["4. Ask a question", "app.py:Question"],
               ["5. A follow-up question", "chat_pdf/answering/answer.py:invoke"]],
    "you": ["You / browser", "terminal, app.js"],
    "lanes": {"app.py": ["server routes", "#1565c0"], "chat_pdf/handlers.py": ["actions", "#6a1b9a"],
              "chat_pdf/answering/graph.py": ["relationships", "#6d4c41"], "chat_pdf/documents/pages.py": ["PDF pages", "#00838f"],
              "chat_pdf/documents/rag.py": ["chunks + store", "#2e7d32"], "chat_pdf/documents/chunking.py": ["cut text", "#558b2f"],
              "chat_pdf/documents/stores.py": ["other DBs", "#827717"], "chat_pdf/documents/housekeeping.py": ["storage limits", "#a0522d"],
              "chat_pdf/answering/providers.py": ["model keys", "#ad1457"], "chat_pdf/answering/agent.py": ["agent mode", "#4e342e"],
              "chat_pdf/answering/answer.py": ["answering", "#283593"], "chat_pdf/answering/search.py": ["retrieval", "#ef6c00"],
              "chat_pdf/tracing.py": ["TRACE=1", "#455a64"]},
}


def describe(value):
    """Text for the library objects that pass through: prompts, model replies and passages."""
    kind = type(value).__name__
    if kind == "ChatPromptValue":
        return "\n".join(message.content for message in value.to_messages())
    if kind in ("AIMessage", "AIMessageChunk"):
        return repr(value.content)
    if kind == "Document":
        return f"passage from {value.metadata.get('file')}, page {value.metadata.get('page')}: {value.page_content[:200]!r}"
    return None


def drive(tmp):
    """Uses the running app the way the browser does. The model is a stand-in, so no key or quota is used."""
    url = "http://127.0.0.1:7911"
    for _ in range(240):
        try:
            httpx.get(url, timeout=2)
            break
        except httpx.HTTPError:
            time.sleep(0.5)
    from langchain_core.language_models import FakeListChatModel
    from chat_pdf import handlers
    real = handlers.get_llm
    # One stand-in for the whole run, so its replies come in order: answer, rewrite, answer.
    stand_in = FakeListChatModel(responses=["Refunds are accepted within 30 days of purchase.",
                                            "What is the refund policy for sale items?",
                                            "Sale items follow the same refund policy."])
    handlers.get_llm = lambda key=None: real("not-a-real-key") and stand_in
    with httpx.Client(base_url=url, timeout=300) as client:
        client.get("/"); client.get("/api/session"); client.get("/api/documents")
        with open("tests/data/shop_policy.pdf", "rb") as pdf:
            client.post("/api/documents", files={"files": ("shop_policy.pdf", pdf, "application/pdf")}).raise_for_status()
        client.get("/api/documents"); client.get("/api/page", params={"file": "shop_policy.pdf", "number": 1})
        assert '"done": true' in client.post("/api/ask", json={"question": "What is the refund policy?"}).text
        history = [{"role": "user", "content": "What is the refund policy?"},
                   {"role": "assistant", "content": "Refunds are accepted within 30 days of purchase."}]
        assert '"done": true' in client.post("/api/ask", json={"question": "And for sale items?", "history": history}).text
