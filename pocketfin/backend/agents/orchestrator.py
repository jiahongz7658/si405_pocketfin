"""
Orchestrator Agent
Coordinates the full pipeline:
  OCR → Extract → Index → Retrieve → Analyse → Viz → Translate → Evaluate
"""
import uuid
from typing import Optional

from tools.ocr import extract_text
from tools.retrieval import HybridIndex, chunk_document, rewrite_query
from tools.viz import build_viz_specs
from agents.extractor import classify_doc_type, extract_financial_fields
from agents.analyst import generate_report, detect_pain_points, answer_question
from agents.translator import translate_report, translate_pain_points
from agents.evaluator import evaluate_response

# In-memory session store (replace with Redis/DB for production)
_sessions: dict = {}

import re as _re

_STATEMENT_PATTERNS = {
    "income_statement": _re.compile(
        r"(statement[s]? of operations|income statement|statement[s]? of (comprehensive )?income|profit.{0,10}loss account)",
        _re.IGNORECASE,
    ),
    "balance_sheet": _re.compile(
        r"(balance sheet|statement[s]? of financial position|consolidated balance)",
        _re.IGNORECASE,
    ),
    "cash_flow_statement": _re.compile(
        r"(statement[s]? of cash flow|cash flow statement)",
        _re.IGNORECASE,
    ),
}


def _detect_statement_types(text: str) -> list:
    """Return list of statement type keys found in text."""
    return [k for k, pat in _STATEMENT_PATTERNS.items() if pat.search(text)]


def _split_into_sections(text: str, statement_types: list) -> list:
    """
    Split a combined text blob into per-statement sections.
    Each item is (section_text, statement_type_hint, fake_filename).
    Uses the first occurrence of each statement header as a split boundary.
    """
    # Find the character positions where each pattern first matches
    positions = {}
    for st in statement_types:
        m = _STATEMENT_PATTERNS[st].search(text)
        if m:
            positions[st] = m.start()

    # Sort by position
    ordered = sorted(positions.items(), key=lambda x: x[1])
    if not ordered:
        return [(text, None, "document.txt")]

    sections = []
    for i, (st, start) in enumerate(ordered):
        end = ordered[i + 1][1] if i + 1 < len(ordered) else len(text)
        section_text = text[start:end].strip()
        sections.append((section_text, st, f"{st}.txt"))
    return sections


def process_document(
    file_bytes: bytes,
    filename: str,
    target_lang: str = "en"
) -> dict:
    """
    Full pipeline for a newly uploaded document.
    Returns session_id + complete analysis.
    """
    session_id = str(uuid.uuid4())

    # ── Step 1: OCR ──────────────────────────────────────────────
    ocr_result = extract_text(file_bytes, filename)
    raw_text = ocr_result["raw_text"]

    if not raw_text or len(raw_text.strip()) < 20:
        return {
            "session_id": session_id,
            "error": "Could not extract text from the document. Please try a clearer scan or paste the text directly.",
            "doc_type": "unknown",
        }

    # ── Step 2: Check for multi-statement single PDF ─────────────
    detected_types = _detect_statement_types(raw_text)
    if len(detected_types) >= 2:
        # Single file contains multiple statement types — split and use multi-doc pipeline
        sections = _split_into_sections(raw_text, detected_types)
        # Re-use OCR bytes trick: pass sections as fake (bytes, filename) pairs
        # where bytes is the section text encoded as utf-8
        fake_file_list = [(sec_text.encode("utf-8"), fake_name) for sec_text, _, fake_name in sections]
        result = process_multi_document(fake_file_list, target_lang)
        result["session_id"] = session_id  # keep the original session_id
        return result

    # ── Step 3: Classify + Extract (single statement) ────────────
    doc_type = classify_doc_type(raw_text)
    schema = extract_financial_fields(raw_text, doc_type, filename)

    # ── Step 3: Chunk + Index ────────────────────────────────────
    chunks = chunk_document(raw_text, schema, filename)
    index = HybridIndex()
    index.build(chunks)

    # ── Step 4: Retrieve context for report ──────────────────────
    query = "summarize overall financial health revenue expenses profit cash"
    rewritten_query = rewrite_query(query)
    context_chunks = index.search(rewritten_query, top_k=6)

    # ── Step 5: Generate report + pain points ────────────────────
    report_en = generate_report(schema, context_chunks)
    pain_points_en = detect_pain_points(schema)

    # ── Step 6: Build visualizations ─────────────────────────────
    viz_specs = build_viz_specs(schema, doc_type)

    # ── Step 7: Translate if needed ──────────────────────────────
    report = translate_report(report_en, target_lang) if target_lang != "en" else report_en
    pain_points = translate_pain_points(pain_points_en, target_lang) if target_lang != "en" else pain_points_en

    # ── Step 8: Evaluate (async-safe, non-blocking) ──────────────
    eval_scores = evaluate_response(report_en, context_chunks, query)

    # ── Store session ────────────────────────────────────────────
    _sessions[session_id] = {
        "schema": schema,
        "index": index,
        "report_en": report_en,
        "pain_points_en": pain_points_en,
        "doc_type": doc_type,
        "filename": filename,
    }

    return {
        "session_id": session_id,
        "doc_type": doc_type,
        "schema": schema,
        "report": report,
        "pain_points": pain_points,
        "viz_specs": viz_specs,
        "missing_fields": schema.get("missing_fields", []),
        "extraction_confidence": schema.get("extraction_confidence", 0.0),
        "ocr_method": ocr_result.get("method"),
        "eval_scores": eval_scores,
    }


def process_multi_document(
    file_list: list,   # list of (bytes, filename) tuples
    target_lang: str = "en"
) -> dict:
    """
    Process multiple financial documents independently, then combine into one analysis.
    Each file gets its own classify+extract pass; the analyst sees all combined text.
    Returns a response with a primary schema plus a `documents` array of all extracted schemas.
    """
    session_id = str(uuid.uuid4())

    # OCR + classify + extract each file individually
    DOC_PRIORITY = ["income_statement", "balance_sheet", "cash_flow_statement", "tax_summary"]
    documents = []     # list of {doc_type, schema, source_file, ocr_method, confidence}
    combined_raw_text = ""
    seen_doc_types: set = set()

    for file_bytes, filename in file_list:
        ocr_result = extract_text(file_bytes, filename)
        raw_text = ocr_result["raw_text"].strip()
        if not raw_text or len(raw_text) < 20:
            continue
        combined_raw_text += f"\n\n--- {filename} ---\n{raw_text}"
        doc_type = classify_doc_type(raw_text)
        if doc_type == "unknown":
            continue
        schema = extract_financial_fields(raw_text, doc_type, filename)
        documents.append({
            "doc_type": doc_type,
            "schema": schema,
            "source_file": filename,
            "ocr_method": ocr_result.get("method"),
            "confidence": schema.get("extraction_confidence", 0.0),
        })
        seen_doc_types.add(doc_type)

    if not documents:
        return {
            "session_id": session_id,
            "error": "Could not classify any of the uploaded documents. Please try uploading them one at a time.",
            "doc_type": "unknown",
        }

    # Pick the primary document (prefer income_statement → balance_sheet → cash_flow → tax)
    primary_doc = next(
        (d for dt in DOC_PRIORITY for d in documents if d["doc_type"] == dt),
        documents[0]
    )
    primary_schema = primary_doc["schema"]
    primary_doc_type = primary_doc["doc_type"]

    # Build a by-type lookup for easy frontend access
    schemas_by_type = {d["doc_type"]: d["schema"] for d in documents}

    # Index combined text for RAG
    chunks = chunk_document(combined_raw_text, primary_schema, "multi-document")
    index = HybridIndex()
    index.build(chunks)

    query = "summarize overall financial health revenue expenses profit cash"
    rewritten_query = rewrite_query(query)
    context_chunks = index.search(rewritten_query, top_k=6)

    # Generate report using combined schema context
    report_en = generate_report(schemas_by_type, context_chunks)
    pain_points_en = detect_pain_points(schemas_by_type)
    viz_specs = build_viz_specs(primary_schema, primary_doc_type)

    report = translate_report(report_en, target_lang) if target_lang != "en" else report_en
    pain_points = translate_pain_points(pain_points_en, target_lang) if target_lang != "en" else pain_points_en
    eval_scores = evaluate_response(report_en, context_chunks, query)

    _sessions[session_id] = {
        "schema": primary_schema,
        "schemas_by_type": schemas_by_type,
        "index": index,
        "report_en": report_en,
        "pain_points_en": pain_points_en,
        "doc_type": primary_doc_type,
        "filename": "multi-document",
    }

    return {
        "session_id": session_id,
        "doc_type": primary_doc_type,
        "schema": primary_schema,
        "documents": documents,            # NEW: all individual doc schemas
        "schemas_by_type": schemas_by_type,  # NEW: keyed by doc_type for easy lookup
        "report": report,
        "pain_points": pain_points,
        "viz_specs": viz_specs,
        "missing_fields": primary_schema.get("missing_fields", []),
        "extraction_confidence": primary_schema.get("extraction_confidence", 0.0),
        "ocr_method": primary_doc.get("ocr_method"),
        "eval_scores": eval_scores,
    }


def handle_chat(session_id: str, question: str, target_lang: str = "en") -> dict:
    """
    Answer a follow-up question grounded in the session's document.
    """
    session = _sessions.get(session_id)
    if not session:
        return {"answer": "Session not found. Please re-upload your document.", "citations": []}

    schema = session["schema"]
    index: HybridIndex = session["index"]

    rewritten = rewrite_query(question)
    context_chunks = index.search(rewritten, top_k=5)
    answer_en = answer_question(schema, context_chunks, question)
    answer = translate_report(answer_en, target_lang) if target_lang != "en" else answer_en

    citations = [
        f"[SOURCE: {c['source_file']} | {c['field_path']} | page {c['page_hint']}]"
        for c in context_chunks
    ]

    return {"answer": answer, "citations": citations}


def delete_session(session_id: str):
    """Privacy: remove all session data."""
    _sessions.pop(session_id, None)
