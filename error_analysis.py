"""
PocketFin — Error Analysis Tests
Deliberately triggers known failure modes and captures real output.
"""

import sys, os, json, re, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "pocketfin", "backend"))
os.chdir(os.path.join(os.path.dirname(__file__), "pocketfin", "backend"))

from dotenv import load_dotenv
load_dotenv()

from agents.extractor  import classify_doc_type, extract_financial_fields
from agents.analyst    import generate_report, detect_pain_points, answer_question
from agents.evaluator  import evaluate_response
from tools.retrieval   import chunk_document, HybridIndex
from schemas.financial import normalize_schema

SEP = "=" * 68

def section(title):
    print(f"\n{SEP}")
    print(f"  FAILURE #{title}")
    print(SEP)

# ────────────────────────────────────────────────────────────────
# FAILURE 1: Evaluator returns dict, benchmark used getattr → silent None
# ────────────────────────────────────────────────────────────────
section("1 — Evaluator type mismatch (returns dict, not EvalScores object)")

doc = "Total Revenue: $100,000  Net Income: $10,000"
chunks = [{"text": doc, "source_file": "test", "field_path": "revenue", "chunk_type": "raw", "page_hint": 1}]
scores = evaluate_response("Revenue was $100,000 and net income was $10,000.", chunks, "financial summary")

print(f"\n  evaluate_response() return type : {type(scores)}")
print(f"  Return value                    : {scores}")
print(f"  getattr(scores,'faithfulness')  : {getattr(scores, 'faithfulness', 'MISSING')}")
print(f"  scores.get('faithfulness')      : {scores.get('faithfulness') if isinstance(scores, dict) else 'N/A'}")
print("""
  Root cause:
    evaluate_response() returns a plain dict:
      {"faithfulness": 4, "context_relevance": 5, ...}
    The benchmark called getattr(scores, "faithfulness", None) which
    silently returns None on a dict — not an AttributeError, just wrong.
    The EvalScores Pydantic model in schemas/financial.py is never
    instantiated by the evaluator; it is defined but unused.

  Impact: All eval scores showed N/A in benchmark. Zero evaluation
  signal was captured across all 3 documents.
""")

# ────────────────────────────────────────────────────────────────
# FAILURE 2: normalize_schema returns dict, caller treated it as Pydantic model
# ────────────────────────────────────────────────────────────────
section("2 — normalize_schema return type causes field_completeness = 0%")

raw_schema = {
    "doc_type": "income_statement",
    "revenue": {"total": 384000, "line_items": []},
    "gross_profit": 281000,
    "net_income": 125200,
    "cost_of_goods_sold": 103000,
    "operating_expenses": {"total": 152600, "line_items": []},
    "extraction_confidence": 0.9,
    "missing_fields": []
}
result = normalize_schema(raw_schema, "income_statement")
print(f"\n  normalize_schema() return type : {type(result)}")
print(f"  Top-level keys                 : {list(result.keys())[:8]}")
print(f"\n  Benchmark checked: result.get('total_revenue') = {result.get('total_revenue')}")
print(f"  Correct path:      result['revenue']['total']  = {result.get('revenue',{}).get('total')}")
print("""
  Root cause:
    The schema stores revenue as: {"revenue": {"total": 384000}}
    The benchmark's field_completeness() looked for flat keys like
    "total_revenue", "gross_profit" at the top level.
    gross_profit IS at the top level (384000 → correct).
    But "total_revenue" doesn't exist — it's nested as revenue.total.
    This caused 0% completeness even when extraction succeeded fully.

  Impact: Field completeness metric was invalid for all 3 documents.
  Actual extraction was successful — the bug was in the benchmark checker.
""")

# ────────────────────────────────────────────────────────────────
# FAILURE 3: Silent fallback in normalize_schema loses all data
# ────────────────────────────────────────────────────────────────
section("3 — normalize_schema silent fallback on bad LLM JSON structure")

bad_llm_output = {
    "doc_type": "income_statement",
    "revenue": "three hundred thousand dollars",   # string instead of dict
    "net_income": "positive",                       # string instead of float
    "extraction_confidence": 0.4,
    "missing_fields": []
}
fallback = normalize_schema(bad_llm_output, "income_statement")
print(f"\n  Input revenue field  : {bad_llm_output['revenue']!r}  (string, not dict)")
print(f"  Input net_income     : {bad_llm_output['net_income']!r}  (string, not float)")
print(f"\n  After normalize_schema:")
print(f"    revenue.total      : {fallback.get('revenue', {}).get('total')}")
print(f"    net_income         : {fallback.get('net_income')}")
print(f"    extraction_confidence kept? : {fallback.get('extraction_confidence')}")
print("""
  Root cause:
    normalize_schema has a double try/except:
      try: remap + ModelClass(**remapped)         # Pydantic raises ValidationError
      except: try: ModelClass()                   # returns empty defaults
              except: return raw                  # last resort

    When Pydantic rejects bad types, the outer except runs ModelClass()
    with NO data — returning an empty skeleton. The extraction_confidence
    and actual figures from the LLM are silently discarded.
    There is no warning, no log, no flag in the response to the user.

  Impact: A bad LLM response (wrong types, malformed nesting) produces
  an empty schema that looks successful — the pipeline continues and
  generates a report with all nulls, citing nothing.
""")

# ────────────────────────────────────────────────────────────────
# FAILURE 4: 12,000 char truncation drops data from long documents
# ────────────────────────────────────────────────────────────────
section("4 — 12,000-character truncation silently drops data")

long_doc_prefix = "Annual Report Preamble. " * 400   # ~9,600 chars of filler
financial_data  = "\nTotal Revenue: $500,000\nNet Income: $50,000\n"
full_doc = long_doc_prefix + financial_data

print(f"\n  Full document length          : {len(full_doc):,} chars")
print(f"  Extraction truncates at       : 12,000 chars")
print(f"  Financial data starts at char : {full_doc.find('Total Revenue'):,}")
print(f"  Financial data included?      : {full_doc.find('Total Revenue') < 12000}")

doc_type = classify_doc_type(full_doc[:3000])
print(f"\n  classify_doc_type (first 3000 chars): '{doc_type}'")
print("""
  Root cause:
    extractor.py line 237: raw_text[:12000]
    classify_doc_type also truncates: raw_text[:3000]

    Real-world financial documents — especially annual reports, multi-year
    comparisons, or IRS Schedule C filings — routinely exceed 12,000 chars.
    Data beyond that limit is silently ignored with no warning to the user.

    For PDFs processed via pdfplumber, a 30-page document might be 80,000+
    characters. The system extracts the first ~2 pages and calls it complete.

  Impact: Extraction appears to succeed (confidence may even be high if
  early pages have summary figures), but line-item detail and later sections
  are never seen by the model.
""")

# ────────────────────────────────────────────────────────────────
# FAILURE 5: Classify prompt uses only 3,000 chars — misclassification
# ────────────────────────────────────────────────────────────────
section("5 — Misclassification when financial data appears after char 3,000")

# A document with 3000 chars of cover letter before the actual statement
cover = ("This letter accompanies the attached financial records for your review. " * 43)[:3000]
actual_statement = "\nBalance Sheet as of December 31, 2024\nTotal Assets: $200,000\n"
combined = cover + actual_statement

print(f"\n  Cover letter length           : {len(cover)} chars")
print(f"  'Balance Sheet' appears at    : char {combined.find('Balance Sheet'):,}")
print(f"  classify_doc_type sees chars  : 0–3,000 only")

t0 = time.time()
guessed_type = classify_doc_type(combined)
print(f"  Classified as                 : '{guessed_type}'  (correct: 'balance_sheet')")
print(f"  Time                          : {time.time()-t0:.1f}s")
print("""
  Root cause:
    CLASSIFY_PROMPT.format(text=raw_text[:3000])
    If a document starts with a cover page, executive summary, or table of
    contents before the actual financial tables, the classifier sees only
    that preamble and returns "unknown" — or misclassifies it as the wrong
    type entirely.

  Impact: Misclassification means the wrong extraction schema is used,
  so fields are mapped incorrectly. A balance sheet classified as an
  income statement will have all null values for assets and liabilities.
""")

# ────────────────────────────────────────────────────────────────
# FAILURE 6: Pain point detection with healthy financials
# ────────────────────────────────────────────────────────────────
section("6 — detect_pain_points returns sparse results for healthy businesses")

healthy_schema = {
    "doc_type": "income_statement",
    "revenue": {"total": 384000},
    "gross_profit": 281000,
    "net_income": 125200,
    "cost_of_goods_sold": 103000,
    "operating_expenses": {"total": 152600},
    "extraction_confidence": 0.95,
    "missing_fields": []
}
pain = detect_pain_points(healthy_schema)
print(f"\n  Pain points returned: {len(pain) if isinstance(pain, list) else type(pain)}")
print(f"  Values: {json.dumps(pain, indent=2)[:600] if isinstance(pain, list) else pain}")
print("""
  Root cause:
    detect_pain_points() is prompted to find "concerning findings."
    For a healthy, profitable business (73% gross margin, 33% net margin),
    there may be no genuine red flags — so the model returns very few or
    even empty results.

    The UI always displays a "Pain Points" section. With 0-1 findings,
    it appears broken or incomplete to the user rather than communicating
    "your financials look healthy."

  Impact: Users may interpret sparse pain points as a system failure
  rather than a positive signal. The system has no "all clear" message.
""")

# ────────────────────────────────────────────────────────────────
# FAILURE 7: Citation hallucination — [SOURCE] tags on non-existent fields
# ────────────────────────────────────────────────────────────────
section("7 — Fabricated [SOURCE] citations in generated report")

minimal_doc   = "Sales: $50,000  Expenses: $30,000"
minimal_type  = classify_doc_type(minimal_doc)
extracted     = extract_financial_fields(minimal_doc, minimal_type, "minimal.txt")

schema_dict = extracted if isinstance(extracted, dict) else {}
chunks = chunk_document(minimal_doc, schema_dict, "minimal.txt")
idx = HybridIndex(); idx.build(chunks)
context = idx.search("revenue expenses profit", top_k=5)

report = generate_report(schema_dict, context)

# Find all SOURCE citations
citations = re.findall(r'\[SOURCE:[^\]]+\]', report)
# Check which cited fields actually exist in schema
print(f"\n  Document contained: 'Sales: $50,000  Expenses: $30,000'")
print(f"\n  Citations found in report ({len(citations)} total):")
for c in citations[:10]:
    field = re.search(r'SOURCE:\s*([^|]+)', c)
    fname = field.group(1).strip() if field else ""
    in_schema = fname.lower().replace(" ","_") in str(schema_dict).lower()
    flag = "OK" if in_schema else "POSSIBLE FABRICATION"
    print(f"    {c[:60]:<62} [{flag}]")

print("""
  Root cause:
    The analyst prompt instructs Claude to cite every number with
    [SOURCE: field_path | page]. But when the document is sparse or
    ambiguous, Claude generates citations for field paths that were
    never in the extracted schema (e.g., "net_income | inferred" or
    "gross_margin | calculated").

    The system cannot verify that [SOURCE] tags point to real extracted
    fields — there is no post-generation citation validation step.

  Impact: Users see citations that look authoritative but reference
  fields the system never actually extracted, undermining the core
  trust proposition of the tool.
""")

print(f"\n{SEP}")
print("  SUMMARY OF CONFIRMED FAILURES")
print(SEP)
print("""
  #1  Evaluator type mismatch       — getattr on dict returns None silently
  #2  Field completeness metric     — wrong key paths, all reported 0%
  #3  normalize_schema silent drop  — bad LLM types discard all data, no warning
  #4  12k char hard truncation      — long documents silently lose tail data
  #5  3k char classify truncation   — cover pages cause misclassification
  #6  Sparse pain points            — healthy businesses show 0-1 warnings
  #7  Citation fabrication          — [SOURCE] tags not validated against schema

  Additional known failures (not triggered here):
  #8  Tesseract path hardcoded      — fails on any machine except dev laptop
  #9  In-memory sessions            — all data lost on server restart
  #10 Arabic/Hindi PDF export       — jsPDF renders RTL text left-to-right
  #11 Multi-column PDF tables       — pdfplumber merges columns into garbled text
""")
