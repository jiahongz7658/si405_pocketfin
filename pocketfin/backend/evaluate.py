"""
PocketFin Evaluation Script
Run with: python evaluate.py
Backend must be running on port 8000.
"""

import requests
import json
import time

API = "http://localhost:8000"

# ─────────────────────────────────────────────
# TEST DOCUMENTS  (known ground-truth values)
# ─────────────────────────────────────────────

TEST_DOCS = [
    {
        "name": "Simple Income Statement",
        "doc_type": "income_statement",
        "text": """
INCOME STATEMENT
For the Year Ended December 31, 2024

Revenue
  Product Sales          $310,000
  Service Revenue        $110,000
Total Revenue                          $420,000

Cost of Goods Sold                     $185,000
Gross Profit                           $235,000

Operating Expenses
  Salaries               $84,000
  Rent                   $36,000
  Utilities              $12,000
  Marketing              $10,000
Total Operating Expenses               $142,000

Operating Income                        $93,000
Interest Expense                         $5,000
Income Before Tax                       $88,000
Income Tax Expense                      $10,000
Net Income                              $78,000
""",
        "ground_truth": {
            "revenue.total":            420000,
            "cost_of_goods_sold":       185000,
            "gross_profit":             235000,
            "operating_expenses.total": 142000,
            "net_income":               78000,
            "income_tax_expense":       10000,
        },
        "chat_questions": [
            ("What was total revenue?",      "420,000"),
            ("What was net income?",         "78,000"),
            ("What was the biggest expense?","Salaries"),
        ],
    },
    {
        "name": "Simple Balance Sheet",
        "doc_type": "balance_sheet",
        "text": """
BALANCE SHEET
As of December 31, 2024

ASSETS
Current Assets
  Cash and Cash Equivalents      $45,000
  Accounts Receivable            $38,000
  Inventory                      $27,000
  Prepaid Expenses                $5,000
Total Current Assets                        $115,000

Non-Current Assets
  Equipment                      $80,000
  Accumulated Depreciation      ($20,000)
Total Non-Current Assets                     $60,000

Total Assets                                $175,000

LIABILITIES
Current Liabilities
  Accounts Payable               $22,000
  Short-term Debt                $15,000
Total Current Liabilities                    $37,000

Non-Current Liabilities
  Long-term Debt                 $48,000
Total Non-Current Liabilities                $48,000

Total Liabilities                            $85,000

EQUITY
Retained Earnings                $62,000
Common Stock                     $28,000
Total Equity                                 $90,000

Total Liabilities and Equity                $175,000
""",
        "ground_truth": {
            "assets.total_assets":                   175000,
            "assets.current.cash":                    45000,
            "assets.current.accounts_receivable":     38000,
            "assets.current.total_current":          115000,
            "liabilities.total_liabilities":          85000,
            "liabilities.current.total_current":      37000,
            "equity.total_equity":                    90000,
            "equity.retained_earnings":               62000,
        },
        "chat_questions": [
            ("What are total assets?",         "175,000"),
            ("How much cash does the company have?", "45,000"),
            ("What is total equity?",          "90,000"),
        ],
    },
    {
        "name": "Simple Cash Flow Statement",
        "doc_type": "cash_flow_statement",
        "text": """
STATEMENT OF CASH FLOWS
For the Year Ended December 31, 2024

Operating Activities
  Net Income                          $78,000
  Depreciation & Amortization         $8,000
  Change in Accounts Receivable      ($5,000)
  Change in Inventory                ($3,000)
  Change in Accounts Payable          $4,000
Net Cash from Operating Activities              $82,000

Investing Activities
  Purchase of Equipment             ($25,000)
Net Cash from Investing Activities             ($25,000)

Financing Activities
  Loan Proceeds                      $20,000
  Loan Repayments                   ($15,000)
  Owner Draws                       ($10,000)
Net Cash from Financing Activities              ($5,000)

Net Change in Cash                              $52,000
Beginning Cash Balance                         ($7,000)
Ending Cash Balance                            $45,000
""",
        "ground_truth": {
            "operating_activities.net_cash":  82000,
            "investing_activities.net_cash": -25000,
            "financing_activities.net_cash":  -5000,
            "net_change_in_cash":             52000,
            "ending_cash_balance":            45000,
        },
        "chat_questions": [
            ("What was cash from operations?",   "82,000"),
            ("What is the ending cash balance?", "45,000"),
        ],
    },
]


# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def get_nested(obj, dotpath):
    """Traverse a dot-path like 'assets.current.cash' in a nested dict."""
    for key in dotpath.split("."):
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def pct(correct, total):
    return f"{correct}/{total} ({100*correct//total}%)" if total else "N/A"


def check_field(schema, field, expected):
    """Returns (extracted_val, is_correct)."""
    val = get_nested(schema, field)
    if val is None:
        return None, False
    # Allow 1% tolerance for rounding
    tolerance = abs(expected) * 0.01 + 1
    correct = abs(float(val) - float(expected)) <= tolerance
    return val, correct


def check_chat(answer, expected_substring):
    """Check if expected value appears in the answer (case-insensitive)."""
    return expected_substring.lower().replace(",", "") in answer.lower().replace(",", "")


def divider(char="─", width=72):
    print(char * width)


def header(text):
    divider("═")
    print(f"  {text}")
    divider("═")


# ─────────────────────────────────────────────
# MAIN EVALUATION
# ─────────────────────────────────────────────

def run_evaluation():
    header("PocketFin — Automated Evaluation")
    print()

    summary_rows = []   # for final table
    all_field_correct = 0
    all_field_total   = 0
    all_chat_correct  = 0
    all_chat_total    = 0
    all_eval_scores   = []

    for i, doc in enumerate(TEST_DOCS, 1):
        print(f"  TEST {i}: {doc['name']}")
        divider()

        # ── 1. Upload ──
        t0 = time.time()
        resp = requests.post(
            f"{API}/analyze",
            data={"text": doc["text"], "target_lang": "en"},
        )
        elapsed = round(time.time() - t0, 2)

        if not resp.ok:
            print(f"  [FAIL] HTTP {resp.status_code}: {resp.text[:200]}")
            print()
            continue

        data = resp.json()
        session_id = data.get("session_id")
        schema     = data.get("schema", {})
        doc_type   = data.get("doc_type", "unknown")
        confidence = data.get("extraction_confidence", 0)
        eval_scores = data.get("eval_scores", {})

        print(f"  Detected doc type : {doc_type}  (expected: {doc['doc_type']})")
        print(f"  Type correct      : {'YES' if doc_type == doc['doc_type'] else 'NO'}")
        print(f"  Extraction conf   : {round(confidence * 100)}%")
        print(f"  Response time     : {elapsed}s")
        print()

        # ── 2. Field extraction accuracy ──
        print("  Field Extraction Accuracy:")
        f_correct = 0
        f_total   = len(doc["ground_truth"])
        rows = []
        for field, expected in doc["ground_truth"].items():
            val, ok = check_field(schema, field, expected)
            status = "PASS" if ok else ("MISSING" if val is None else "FAIL")
            rows.append((field, expected, val, status))
            if ok:
                f_correct += 1

        col_w = 38
        print(f"  {'Field':<{col_w}} {'Expected':>12}  {'Extracted':>12}  Status")
        print(f"  {'-'*col_w} {'--------':>12}  {'--------':>12}  ------")
        for field, expected, val, status in rows:
            mark = "✓" if status == "PASS" else ("?" if status == "MISSING" else "✗")
            print(f"  {field:<{col_w}} {expected:>12,.0f}  {str(val or '—'):>12}  {mark} {status}")

        all_field_correct += f_correct
        all_field_total   += f_total
        print(f"\n  Result: {pct(f_correct, f_total)} fields correct\n")

        # ── 3. Eval scores ──
        if eval_scores:
            print("  LLM-as-Judge Eval Scores:")
            for k, v in eval_scores.items():
                bar = "█" * int(float(v) * 20) if isinstance(v, (int, float)) else ""
                print(f"    {k:<20} {v}  {bar}")
            all_eval_scores.append(eval_scores)
            print()

        # ── 4. Chat Q&A grounding ──
        if session_id and doc.get("chat_questions"):
            print("  Chat Q&A Grounding:")
            c_correct = 0
            c_total   = len(doc["chat_questions"])
            for question, expected_val in doc["chat_questions"]:
                r = requests.post(
                    f"{API}/chat",
                    json={"session_id": session_id, "question": question, "target_lang": "en"},
                )
                answer = r.json().get("answer", "") if r.ok else ""
                ok = check_chat(answer, expected_val)
                mark = "✓" if ok else "✗"
                short_ans = answer[:80].replace("\n", " ") + ("..." if len(answer) > 80 else "")
                print(f"    {mark}  Q: {question}")
                print(f"       A: {short_ans}")
                if ok:
                    c_correct += 1
            all_chat_correct += c_correct
            all_chat_total   += c_total
            print(f"\n  Result: {pct(c_correct, c_total)} questions answered correctly\n")

        # ── Cleanup ──
        if session_id:
            requests.delete(f"{API}/session/{session_id}")

        summary_rows.append({
            "name":       doc["name"],
            "type_ok":    "YES" if doc_type == doc["doc_type"] else "NO",
            "confidence": f"{round(confidence*100)}%",
            "fields":     pct(f_correct, f_total),
            "time":       f"{elapsed}s",
        })
        print()

    # ── SUMMARY TABLE ──
    header("Summary")
    print()
    w = [28, 8, 12, 14, 8]
    cols = ["Document", "Type OK", "Confidence", "Fields Correct", "Time"]
    print("  " + "  ".join(f"{c:<{w[i]}}" for i, c in enumerate(cols)))
    divider()
    for row in summary_rows:
        vals = [row["name"], row["type_ok"], row["confidence"], row["fields"], row["time"]]
        print("  " + "  ".join(f"{v:<{w[i]}}" for i, v in enumerate(vals)))
    divider()

    print()
    print(f"  OVERALL FIELD ACCURACY : {pct(all_field_correct, all_field_total)}")
    if all_chat_total:
        print(f"  CHAT Q&A ACCURACY      : {pct(all_chat_correct, all_chat_total)}")
    if all_eval_scores:
        keys = all_eval_scores[0].keys()
        print("  AVG EVAL SCORES        :", end="")
        for k in keys:
            vals = [float(s[k]) for s in all_eval_scores if k in s and isinstance(s[k], (int, float))]
            avg = sum(vals) / len(vals) if vals else 0
            print(f"  {k}={round(avg, 2)}", end="")
        print()
    print()
    divider("═")
    print()


if __name__ == "__main__":
    try:
        requests.get(f"{API}/health", timeout=3)
    except Exception:
        print(f"\n  ERROR: Backend not reachable at {API}")
        print("  Start it with:  cd backend && uvicorn main:app --reload\n")
        exit(1)

    run_evaluation()
