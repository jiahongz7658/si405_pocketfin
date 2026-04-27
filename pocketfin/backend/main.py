"""
PocketFin Backend — FastAPI
Run: uvicorn main:app --reload --port 8000
"""
import os
from dotenv import load_dotenv
load_dotenv()  # must run before agent imports so ANTHROPIC_API_KEY is set

from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from schemas.financial import ChatRequest, ChatResponse
from agents.orchestrator import process_document, handle_chat, delete_session

app = FastAPI(
    title="PocketFin API",
    description="Agentic financial document analyzer for small business owners",
    version="1.0.0"
)

# Allow React frontend to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE_MB", 10)) * 1024 * 1024


# ── Health Check ──────────────────────────────────────────────────
@app.get("/")
def root():
    return {"status": "ok", "service": "PocketFin API v1.0"}


# ── Upload + Analyze ──────────────────────────────────────────────
@app.post("/analyze")
async def analyze_document(request: Request):
    """
    Upload one or more financial documents (PDF/image/text) or paste raw text.
    Multiple files are combined into a single analysis.
    """
    from tools.ocr import extract_text

    form = await request.form()
    uploaded = [v for k, v in form.multi_items() if k == "files" and hasattr(v, "filename") and v.filename]
    text = (form.get("text") or "").strip()
    target_lang = form.get("target_lang") or "en"

    if not uploaded and not text:
        raise HTTPException(status_code=400, detail="Provide either a file upload or pasted text.")

    if uploaded:
        if len(uploaded) == 1:
            contents = await uploaded[0].read()
            if len(contents) > MAX_FILE_SIZE:
                raise HTTPException(status_code=413, detail=f"File too large. Max {MAX_FILE_SIZE // 1024 // 1024}MB.")
            filename = uploaded[0].filename
            result = process_document(contents, filename, target_lang)
        else:
            # Multiple files: extract each independently, combine for analysis
            from agents.orchestrator import process_multi_document
            file_list = []
            for f in uploaded:
                raw = await f.read()
                if len(raw) > MAX_FILE_SIZE:
                    raise HTTPException(status_code=413, detail=f"File '{f.filename}' too large. Max {MAX_FILE_SIZE // 1024 // 1024}MB.")
                file_list.append((raw, f.filename))
            result = process_multi_document(file_list, target_lang)
    else:
        contents = text.encode("utf-8")
        filename = "pasted_text.txt"
        result = process_document(contents, filename, target_lang)

    if "error" in result:
        raise HTTPException(status_code=422, detail=result["error"])

    return result


# ── Chat ──────────────────────────────────────────────────────────
@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """
    Ask a follow-up question about an already-analyzed document.
    Requires session_id from the /analyze response.
    """
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    result = handle_chat(req.session_id, req.question, req.target_lang)
    return result


# ── Translate existing report ─────────────────────────────────────
@app.post("/translate")
async def translate(session_id: str = Form(...), target_lang: str = Form(...)):
    """Re-translate an existing session's report to a new language."""
    from agents.orchestrator import _sessions
    from agents.translator import translate_report, translate_pain_points

    session = _sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found. Please re-upload your document.")

    report = translate_report(session["report_en"], target_lang)
    pain_points_en = session.get("pain_points_en", [])
    pain_points = translate_pain_points(pain_points_en, target_lang)
    return {"report": report, "pain_points": pain_points, "target_lang": target_lang}


# ── Delete session (privacy) ──────────────────────────────────────
@app.delete("/session/{session_id}")
async def clear_session(session_id: str):
    """Delete all data for a session. Called when user closes the app."""
    delete_session(session_id)
    return {"deleted": True, "session_id": session_id}


# ── Supported languages ───────────────────────────────────────────
@app.get("/languages")
def get_languages():
    return {
        "languages": [
            {"code": "en", "label": "English"},
            {"code": "es", "label": "Español"},
            {"code": "zh", "label": "中文"},
            {"code": "fr", "label": "Français"},
            {"code": "ar", "label": "العربية"},
            {"code": "hi", "label": "हिन्दी"},
            {"code": "pt", "label": "Português"},
            {"code": "vi", "label": "Tiếng Việt"},
        ]
    }
