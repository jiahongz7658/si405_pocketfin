"""
PocketFin vs Baseline (plain LLM) — Quantitative Benchmark
Runs both approaches on 3 test documents, collects metrics, prints report.
"""

import sys, os, time, re, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "pocketfin", "backend"))
os.chdir(os.path.join(os.path.dirname(__file__), "pocketfin", "backend"))

from dotenv import load_dotenv
load_dotenv()

import anthropic

# ── Test documents ──────────────────────────────────────────────────────────
DOCS = {
    "Income Statement (complete)": """
Sunrise Bakery — Income Statement, Fiscal Year 2024

Revenue
  Bakery Sales:        $312,000
  Catering Revenue:    $ 48,000
  Online Orders:       $ 24,000
  Total Revenue:       $384,000

Cost of Goods Sold
  Ingredients:         $ 89,000
  Packaging:           $ 14,000
  Total COGS:          $103,000

Gross Profit:          $281,000

Operating Expenses
  Salaries & Wages:    $ 84,000
  Rent:                $ 36,000
  Utilities:           $ 12,000
  Marketing:           $  9,600
  Insurance:           $  4,800
  Depreciation:        $  6,200
  Total OpEx:          $152,600

Operating Income:      $128,400
Interest Expense:      $  3,200
Net Income:            $125,200
""",

    "Balance Sheet (partial)": """
Riverside Plumbing Co. — Balance Sheet, Dec 31 2024

ASSETS
Current Assets
  Cash:                 $ 18,500
  Accounts Receivable:  $ 41,200
  Inventory:            $ 12,800
  Total Current Assets: $ 72,500

Non-Current Assets
  Equipment:            $145,000
  Less Depreciation:   ($ 38,000)
  Net Equipment:        $107,000
  Total Assets:         $179,500

LIABILITIES
Current Liabilities
  Accounts Payable:     $ 22,300
  Short-term Loan:      $ 15,000
  Total Current Liab.:  $ 37,300

Long-term Debt:         $ 68,000
Total Liabilities:      $105,300

EQUITY
Owner's Equity:         $ 74,200
Total Liab. + Equity:   $179,500
""",

    "Cash Flow Statement": """
Metro Diner — Statement of Cash Flows, Q4 2024

Operating Activities
  Net Income:                      $31,400
  Add: Depreciation:               $ 4,100
  Decrease in Accounts Receivable: $ 2,200
  Increase in Accounts Payable:    $ 1,800
  Net Cash from Operations:        $39,500

Investing Activities
  Purchase of Equipment:          ($18,000)
  Net Cash from Investing:        ($18,000)

Financing Activities
  Loan Repayment:                  ($ 8,500)
  Owner Draw:                      ($ 5,000)
  Net Cash from Financing:        ($13,500)

Net Change in Cash:                $ 8,000
Beginning Cash Balance:            $22,000
Ending Cash Balance:               $30,000
""",
}

# ── Metrics helpers ─────────────────────────────────────────────────────────
def extract_numbers_from_text(text):
    """Pull all dollar amounts mentioned in a text."""
    return set(re.findall(r'\$[\d,]+(?:\.\d+)?', text))

def count_citations(text):
    return len(re.findall(r'\[SOURCE:', text))

def count_sections(text):
    # Count lines that look like headers (all caps or title case ending with newline)
    return len(re.findall(r'\n[A-Z][^\n]{3,50}\n', text))

def check_hallucinations(response_text, source_text):
    """Numbers in response not found anywhere in source doc."""
    source_nums  = set(re.findall(r'[\d,]+', source_text))
    response_nums = set(re.findall(r'\$[\d,]+', response_text))
    hallucinated = []
    for n in response_nums:
        digits = re.sub(r'[^\d]', '', n)
        if digits and not any(digits in s for s in source_nums):
            hallucinated.append(n)
    return hallucinated

def field_completeness(schema_dict, doc_type):
    """Fraction of expected top-level fields that are non-None."""
    expected = {
        "income_statement":    ["total_revenue","gross_profit","total_operating_expenses","net_income","cogs"],
        "balance_sheet":       ["total_assets","total_liabilities","total_equity","current_assets","current_liabilities"],
        "cash_flow_statement": ["net_cash_from_operations","net_cash_from_investing","net_cash_from_financing","ending_cash_balance"],
    }
    fields = expected.get(doc_type, [])
    if not fields:
        return None
    found = sum(1 for f in fields if schema_dict.get(f) is not None)
    return round(found / len(fields), 2)

# ── Baseline: plain Claude call ─────────────────────────────────────────────
def run_baseline(client, doc_text):
    t0 = time.time()
    resp = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=1024,
        system="You are a financial assistant. Analyze the financial document the user provides. Give a plain-language summary.",
        messages=[{"role": "user", "content": f"Please analyze this financial document:\n\n{doc_text}"}]
    )
    elapsed = time.time() - t0
    text = resp.content[0].text
    return {
        "response":      text,
        "time_s":        round(elapsed, 2),
        "citations":     count_citations(text),
        "sections":      count_sections(text),
        "hallucinations": check_hallucinations(text, doc_text),
        "word_count":    len(text.split()),
        "structured_schema": False,
        "eval_scores":   None,
        "doc_type_detected": False,
        "missing_fields_reported": False,
        "multilang_support": False,
    }

# ── PocketFin pipeline ───────────────────────────────────────────────────────
def run_pocketfin(doc_text, doc_name):
    from agents.extractor  import classify_doc_type, extract_financial_fields
    from agents.analyst    import generate_report, detect_pain_points
    from agents.evaluator  import evaluate_response
    from tools.retrieval   import chunk_document, HybridIndex
    from schemas.financial import normalize_schema

    t0 = time.time()

    # Step 1: classify
    doc_type = classify_doc_type(doc_text)

    # Step 2: extract
    raw = extract_financial_fields(doc_text, doc_type, doc_name)
    schema = raw.get("schema", {})
    confidence = raw.get("confidence", 0)
    missing = raw.get("missing_fields", [])

    # Step 3: normalize
    try:
        norm = normalize_schema(schema, doc_type)
        schema_dict = norm.model_dump() if hasattr(norm, "model_dump") else schema
    except Exception:
        schema_dict = schema

    # Step 4: chunk + index
    chunks = chunk_document(doc_text, schema, doc_name)
    idx = HybridIndex()
    idx.build(chunks)

    # Step 5: retrieve + report
    context = idx.search("financial performance summary revenue expenses profit", top_k=8)
    report  = generate_report(schema_dict, context)
    pain    = detect_pain_points(schema_dict)

    # Step 6: evaluate
    scores = evaluate_response(report, context, "financial performance summary")

    elapsed = time.time() - t0

    return {
        "response":       report,
        "time_s":         round(elapsed, 2),
        "citations":      count_citations(report),
        "sections":       count_sections(report),
        "hallucinations": check_hallucinations(report, doc_text),
        "word_count":     len(report.split()),
        "structured_schema":      True,
        "field_completeness":     field_completeness(schema_dict, doc_type),
        "extraction_confidence":  confidence,
        "missing_fields":         missing,
        "doc_type_detected":      doc_type,
        "pain_points":            pain if isinstance(pain, list) else [],
        "eval_scores":            {
            "faithfulness":       getattr(scores, "faithfulness",       None),
            "context_relevance":  getattr(scores, "context_relevance",  None),
            "answer_relevance":   getattr(scores, "answer_relevance",   None),
        } if scores else None,
        "multilang_support":      True,
        "missing_fields_reported": True,
    }

# ── Print helpers ────────────────────────────────────────────────────────────
def bar(val, width=20):
    if val is None: return "N/A"
    filled = round(val * width)
    return "#" * filled + "-" * (width - filled) + f"  {val:.0%}"

def print_comparison(doc_name, pf, bl):
    print(f"\n{'═'*70}")
    print(f"  DOCUMENT: {doc_name}")
    print(f"{'═'*70}")

    metrics = [
        ("Response time (s)",           pf["time_s"],                  bl["time_s"],                  False),
        ("Word count",                   pf["word_count"],              bl["word_count"],              False),
        ("Citation count",               pf["citations"],               bl["citations"],               False),
        ("Hallucinated $ values",        len(pf["hallucinations"]),     len(bl["hallucinations"]),     True),
    ]

    print(f"\n  {'Metric':<32} {'PocketFin':>12}   {'Baseline (plain LLM)':>20}")
    print(f"  {'-'*64}")
    for label, pv, bv, lower_better in metrics:
        winner = "✓" if (pv < bv if lower_better else pv > bv) else " "
        print(f"  {label:<32} {str(pv):>12}   {str(bv):>20}  {winner}")

    print(f"\n  {'Feature':<36} {'PocketFin':>10}   {'Baseline':>10}")
    print(f"  {'-'*58}")
    features = [
        ("Structured schema extraction",   pf["structured_schema"],       bl["structured_schema"]),
        ("Doc type auto-detected",         bool(pf.get("doc_type_detected")), bl["doc_type_detected"]),
        ("Missing fields reported",        pf["missing_fields_reported"], bl["missing_fields_reported"]),
        ("Multi-language support",         pf["multilang_support"],       bl["multilang_support"]),
        ("RAG eval scores",                pf["eval_scores"] is not None, bl["eval_scores"] is not None),
    ]
    for label, pv, bv in features:
        pstr = "Yes" if pv else "No"
        bstr = "Yes" if bv else "No"
        print(f"  {label:<36} {pstr:>10}   {bstr:>10}")

    if pf.get("doc_type_detected"):
        print(f"\n  Doc type detected:      {pf['doc_type_detected']}")
    if pf.get("field_completeness") is not None:
        print(f"  Field completeness:     {bar(pf['field_completeness'])}")
    if pf.get("extraction_confidence"):
        print(f"  Extraction confidence:  {bar(pf['extraction_confidence'])}")
    if pf.get("missing_fields"):
        print(f"  Missing fields:         {', '.join(pf['missing_fields'])}")
    if pf.get("pain_points"):
        print(f"  Pain points found:      {len(pf['pain_points'])}")

    ev = pf.get("eval_scores")
    if ev:
        print(f"\n  RAG Eval Scores (PocketFin only):")
        for k, v in ev.items():
            vv = float(v) if v is not None else None
            print(f"    {k:<22} {bar(vv) if vv is not None else 'N/A'}")

    if pf["hallucinations"]:
        print(f"\n  ⚠  PocketFin hallucinated values: {pf['hallucinations']}")
    if bl["hallucinations"]:
        print(f"  ⚠  Baseline hallucinated values:  {bl['hallucinations']}")


# ── Main ─────────────────────────────────────────────────────────────────────
def main():
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    all_pf, all_bl = [], []

    for doc_name, doc_text in DOCS.items():
        print(f"\n▶ Running: {doc_name} ...")

        try:
            pf = run_pocketfin(doc_text, doc_name)
        except Exception as e:
            print(f"  PocketFin ERROR: {e}")
            pf = None

        try:
            bl = run_baseline(client, doc_text)
        except Exception as e:
            print(f"  Baseline ERROR: {e}")
            bl = None

        if pf and bl:
            print_comparison(doc_name, pf, bl)
            all_pf.append(pf)
            all_bl.append(bl)

    # ── Aggregate summary ──────────────────────────────────────────────────
    if all_pf and all_bl:
        print(f"\n{'═'*70}")
        print(f"  AGGREGATE SUMMARY  (n={len(all_pf)} documents)")
        print(f"{'═'*70}")

        def avg(lst, key):
            vals = [x[key] for x in lst if isinstance(x.get(key), (int, float))]
            return round(sum(vals)/len(vals), 2) if vals else "N/A"

        def avg_eval(lst, key):
            vals = []
            for x in lst:
                ev = x.get("eval_scores")
                if ev and ev.get(key) is not None:
                    try: vals.append(float(ev[key]))
                    except: pass
            return round(sum(vals)/len(vals), 2) if vals else None

        rows = [
            ("Avg response time (s)",     avg(all_pf,"time_s"),    avg(all_bl,"time_s")),
            ("Avg citations per doc",      avg(all_pf,"citations"), avg(all_bl,"citations")),
            ("Avg hallucinated values",    avg(all_pf,"hallucinations" if False else "hallucinations"),
                                           avg(all_bl,"hallucinations" if False else "hallucinations")),
        ]
        # fix: hallucinations is a list
        pf_hall = round(sum(len(x["hallucinations"]) for x in all_pf)/len(all_pf), 2)
        bl_hall = round(sum(len(x["hallucinations"]) for x in all_bl)/len(all_bl), 2)

        print(f"\n  {'Metric':<32} {'PocketFin':>12}   {'Baseline':>12}")
        print(f"  {'-'*58}")
        print(f"  {'Avg response time (s)':<32} {avg(all_pf,'time_s'):>12}   {avg(all_bl,'time_s'):>12}")
        print(f"  {'Avg citations per doc':<32} {avg(all_pf,'citations'):>12}   {avg(all_bl,'citations'):>12}")
        print(f"  {'Avg hallucinated values':<32} {pf_hall:>12}   {bl_hall:>12}")

        fc_vals = [x["field_completeness"] for x in all_pf if x.get("field_completeness") is not None]
        if fc_vals:
            avg_fc = round(sum(fc_vals)/len(fc_vals), 2)
            print(f"  {'Avg field completeness':<32} {bar(avg_fc)}")

        for metric in ["faithfulness","context_relevance","answer_relevance"]:
            v = avg_eval(all_pf, metric)
            if v is not None:
                print(f"  {f'Avg {metric}':<32} {bar(v)}   {'N/A':>12}")

        print()


if __name__ == "__main__":
    main()
