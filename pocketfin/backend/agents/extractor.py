"""
Extractor Agent
Classifies document type and extracts structured JSON schema from raw text.
"""
import json
import re
import os
from anthropic import Anthropic
from schemas.financial import normalize_schema

client = Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

CLASSIFY_PROMPT = """You are a financial document classifier.
Given the text below, identify what type of financial document it is.
Respond with ONLY one of these exact strings:
income_statement
balance_sheet
cash_flow_statement
tax_summary
unknown

Document text:
{text}
"""

EXTRACT_PROMPT = """You are a financial data extraction agent.
Extract ALL financial figures from the document text below into a JSON object.

Document type: {doc_type}
Document text:
{text}

Return a single valid JSON object matching the schema below.
Use null for any field not found in the document. All monetary values must be numbers (no $ signs or commas).
If you see a field in the document that is not listed in the schema, include it anyway using a descriptive snake_case key.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SCHEMA FOR income_statement:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{{
  "doc_type": "income_statement",
  "source_file": "{source_file}",
  "period_start": null,
  "period_end": null,
  "currency": "USD",
  "revenue": {{
    "total": null,
    "line_items": [{{"label": "Product Sales", "amount": null}}, {{"label": "Service Revenue", "amount": null}}]
  }},
  "cost_of_goods_sold": null,
  "gross_profit": null,
  "operating_expenses": {{
    "total": null,
    "line_items": [{{"label": "Rent", "amount": null}}, {{"label": "Salaries", "amount": null}}]
  }},
  "operating_income": null,
  "interest_expense": null,
  "other_income": null,
  "income_before_tax": null,
  "income_tax_expense": null,
  "net_income": null,
  "extraction_confidence": 0.0,
  "missing_fields": []
}}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SCHEMA FOR balance_sheet:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{{
  "doc_type": "balance_sheet",
  "source_file": "{source_file}",
  "as_of_date": null,
  "currency": "USD",
  "assets": {{
    "current": {{
      "cash": null,
      "accounts_receivable": null,
      "inventory": null,
      "prepaid_expenses": null,
      "other_current": null,
      "total_current": null
    }},
    "non_current": {{
      "equipment": null,
      "accumulated_depreciation": null,
      "property": null,
      "intangibles": null,
      "other_non_current": null,
      "total_non_current": null
    }},
    "total_assets": null
  }},
  "liabilities": {{
    "current": {{
      "accounts_payable": null,
      "short_term_debt": null,
      "accrued_liabilities": null,
      "other_current": null,
      "total_current": null
    }},
    "non_current": {{
      "long_term_debt": null,
      "other_non_current": null,
      "total_non_current": null
    }},
    "total_liabilities": null
  }},
  "equity": {{
    "common_stock": null,
    "owner_capital": null,
    "retained_earnings": null,
    "net_income_current_year": null,
    "owner_draws": null,
    "additional_paid_in_capital": null,
    "owner_equity": null,
    "total_equity": null
  }},
  "extraction_confidence": 0.0,
  "missing_fields": []
}}

Note: use "owner_capital" for sole proprietor / LLC contributed capital.
Use "owner_equity" as a generic fallback if no specific equity breakdown is given.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SCHEMA FOR cash_flow_statement:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{{
  "doc_type": "cash_flow_statement",
  "source_file": "{source_file}",
  "period_start": null,
  "period_end": null,
  "currency": "USD",
  "operating_activities": {{
    "net_income": null,
    "adjustments": [
      {{"label": "Depreciation & Amortization", "amount": null}},
      {{"label": "Change in Accounts Receivable", "amount": null}},
      {{"label": "Change in Inventory", "amount": null}},
      {{"label": "Change in Accounts Payable", "amount": null}}
    ],
    "net_cash": null
  }},
  "investing_activities": {{
    "line_items": [
      {{"label": "Capital Expenditures", "amount": null}},
      {{"label": "Purchase of Equipment", "amount": null}}
    ],
    "net_cash": null
  }},
  "financing_activities": {{
    "line_items": [
      {{"label": "Loan Proceeds", "amount": null}},
      {{"label": "Loan Repayments", "amount": null}},
      {{"label": "Owner Draws", "amount": null}}
    ],
    "net_cash": null
  }},
  "net_change_in_cash": null,
  "beginning_cash_balance": null,
  "ending_cash_balance": null,
  "extraction_confidence": 0.0,
  "missing_fields": []
}}

Note: Put ALL investing line items (capex, acquisitions, asset sales, etc.) into investing_activities.line_items.
Put ALL financing line items (debt, equity, dividends, draws) into financing_activities.line_items.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SCHEMA FOR tax_summary:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{{
  "doc_type": "tax_summary",
  "source_file": "{source_file}",
  "tax_year": null,
  "entity_type": null,
  "gross_receipts": null,
  "cost_of_goods_sold": null,
  "gross_profit": null,
  "total_deductions": null,
  "taxable_income": null,
  "net_profit": null,
  "tax_owed": null,
  "schedule_items": [{{"label": "string", "amount": null}}],
  "extraction_confidence": 0.0,
  "missing_fields": []
}}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
MULTI-PERIOD DOCUMENTS:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
If the document covers multiple time periods (e.g. Jan, Feb, Mar or Q1/Q2),
add a "periods" array alongside the standard schema. Each element uses the
same nested structure as the schema above, plus a "period" label:
  "periods": [
    {{"period": "January", "revenue": {{"total": null, ...}}, ...}},
    {{"period": "February", "revenue": {{"total": null, ...}}, ...}}
  ]
Also populate the top-level fields with the most recent period's values.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RULES:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- Extract every number explicitly stated in the document. Never estimate or infer.
- Include any line items not covered by the schema as extra keys or line_items entries.
- extraction_confidence: 0.0–1.0 based on how complete the extraction is.
- missing_fields: list field names (dot-notation) for important nulls that should have values.
- Return ONLY valid JSON. No explanation, no markdown fences.
- COLUMN SELECTION: If the document shows multiple time-period columns (e.g. "Three Months Ended March 29, 2025" vs "March 30, 2024"), always use the MOST RECENT period column for the top-level schema fields. Older comparison columns go into the "periods" array.
- MULTI-STATEMENT DOCUMENTS: If the text contains more than one type of financial statement (e.g. both an income statement and a balance sheet), extract ONLY the section that matches the doc_type above.
"""


def classify_doc_type(raw_text: str) -> str:
    try:
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=20,
            messages=[{"role": "user", "content": CLASSIFY_PROMPT.format(text=raw_text[:3000])}]
        )
        result = resp.content[0].text.strip().lower()
        valid = {"income_statement", "balance_sheet", "cash_flow_statement", "tax_summary"}
        return result if result in valid else "unknown"
    except Exception:
        return "unknown"


def extract_financial_fields(raw_text: str, doc_type: str, source_file: str) -> dict:
    try:
        prompt = EXTRACT_PROMPT.format(
            doc_type=doc_type,
            text=raw_text[:12000],
            source_file=source_file
        )
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=4000,
            messages=[{"role": "user", "content": prompt}]
        )
        raw = resp.content[0].text.strip()
        raw = re.sub(r"```json|```", "", raw).strip()
        parsed = json.loads(raw)
        return normalize_schema(parsed, doc_type)
    except json.JSONDecodeError:
        return {"doc_type": doc_type, "source_file": source_file,
                "extraction_confidence": 0.0, "missing_fields": ["all"],
                "error": "JSON parse failed"}
    except Exception as e:
        return {"doc_type": doc_type, "source_file": source_file,
                "extraction_confidence": 0.0, "missing_fields": ["all"],
                "error": str(e)}
