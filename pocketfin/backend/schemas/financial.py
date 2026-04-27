from pydantic import BaseModel, ConfigDict
from typing import Optional, List, Any
from enum import Enum


class DocType(str, Enum):
    income_statement = "income_statement"
    balance_sheet = "balance_sheet"
    cash_flow = "cash_flow_statement"
    tax_summary = "tax_summary"
    unknown = "unknown"


class LineItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    label: str
    amount: Optional[float] = None


# ── Income Statement ──────────────────────────────────────────────
class RevenueSection(BaseModel):
    model_config = ConfigDict(extra="allow")
    total: Optional[float] = None
    line_items: List[LineItem] = []

class ExpenseSection(BaseModel):
    model_config = ConfigDict(extra="allow")
    total: Optional[float] = None
    line_items: List[LineItem] = []

class IncomeStatement(BaseModel):
    model_config = ConfigDict(extra="allow")
    doc_type: str = "income_statement"
    source_file: str = ""
    period_start: Optional[str] = None
    period_end: Optional[str] = None
    currency: str = "USD"
    revenue: RevenueSection = RevenueSection()
    cost_of_goods_sold: Optional[float] = None
    gross_profit: Optional[float] = None
    operating_expenses: ExpenseSection = ExpenseSection()
    operating_income: Optional[float] = None
    # Below-the-line items
    interest_expense: Optional[float] = None
    other_income: Optional[float] = None
    income_before_tax: Optional[float] = None
    income_tax_expense: Optional[float] = None
    net_income: Optional[float] = None
    extraction_confidence: float = 0.0
    missing_fields: List[str] = []


# ── Balance Sheet ─────────────────────────────────────────────────
class CurrentAssets(BaseModel):
    model_config = ConfigDict(extra="allow")
    cash: Optional[float] = None
    accounts_receivable: Optional[float] = None
    inventory: Optional[float] = None
    prepaid_expenses: Optional[float] = None
    other_current: Optional[float] = None
    total_current: Optional[float] = None

class NonCurrentAssets(BaseModel):
    model_config = ConfigDict(extra="allow")
    equipment: Optional[float] = None
    accumulated_depreciation: Optional[float] = None
    property: Optional[float] = None
    intangibles: Optional[float] = None
    other_non_current: Optional[float] = None
    total_non_current: Optional[float] = None

class Assets(BaseModel):
    model_config = ConfigDict(extra="allow")
    current: CurrentAssets = CurrentAssets()
    non_current: NonCurrentAssets = NonCurrentAssets()
    total_assets: Optional[float] = None

class CurrentLiabilities(BaseModel):
    model_config = ConfigDict(extra="allow")
    accounts_payable: Optional[float] = None
    short_term_debt: Optional[float] = None
    accrued_liabilities: Optional[float] = None
    other_current: Optional[float] = None
    total_current: Optional[float] = None

class NonCurrentLiabilities(BaseModel):
    model_config = ConfigDict(extra="allow")
    long_term_debt: Optional[float] = None
    other_non_current: Optional[float] = None
    total_non_current: Optional[float] = None

class Liabilities(BaseModel):
    model_config = ConfigDict(extra="allow")
    current: CurrentLiabilities = CurrentLiabilities()
    non_current: NonCurrentLiabilities = NonCurrentLiabilities()
    total_liabilities: Optional[float] = None

class Equity(BaseModel):
    model_config = ConfigDict(extra="allow")
    common_stock: Optional[float] = None
    owner_capital: Optional[float] = None          # sole proprietor / LLC
    retained_earnings: Optional[float] = None
    net_income_current_year: Optional[float] = None
    owner_draws: Optional[float] = None
    additional_paid_in_capital: Optional[float] = None
    owner_equity: Optional[float] = None           # generic fallback
    total_equity: Optional[float] = None

class BalanceSheet(BaseModel):
    model_config = ConfigDict(extra="allow")
    doc_type: str = "balance_sheet"
    source_file: str = ""
    as_of_date: Optional[str] = None
    currency: str = "USD"
    assets: Assets = Assets()
    liabilities: Liabilities = Liabilities()
    equity: Equity = Equity()
    extraction_confidence: float = 0.0
    missing_fields: List[str] = []


# ── Cash Flow ─────────────────────────────────────────────────────
class OperatingActivities(BaseModel):
    model_config = ConfigDict(extra="allow")
    net_income: Optional[float] = None
    adjustments: List[LineItem] = []   # depreciation, working capital changes, etc.
    net_cash: Optional[float] = None

class InvestingActivities(BaseModel):
    model_config = ConfigDict(extra="allow")
    line_items: List[LineItem] = []    # all investing items go here
    net_cash: Optional[float] = None

class FinancingActivities(BaseModel):
    model_config = ConfigDict(extra="allow")
    line_items: List[LineItem] = []    # all financing items go here
    net_cash: Optional[float] = None

class CashFlow(BaseModel):
    model_config = ConfigDict(extra="allow")
    doc_type: str = "cash_flow_statement"
    source_file: str = ""
    period_start: Optional[str] = None
    period_end: Optional[str] = None
    currency: str = "USD"
    operating_activities: OperatingActivities = OperatingActivities()
    investing_activities: InvestingActivities = InvestingActivities()
    financing_activities: FinancingActivities = FinancingActivities()
    net_change_in_cash: Optional[float] = None
    beginning_cash_balance: Optional[float] = None
    ending_cash_balance: Optional[float] = None
    extraction_confidence: float = 0.0
    missing_fields: List[str] = []


# ── Tax Summary ───────────────────────────────────────────────────
class TaxSummary(BaseModel):
    model_config = ConfigDict(extra="allow")
    doc_type: str = "tax_summary"
    source_file: str = ""
    tax_year: Optional[int] = None
    entity_type: Optional[str] = None
    gross_receipts: Optional[float] = None
    cost_of_goods_sold: Optional[float] = None
    gross_profit: Optional[float] = None
    total_deductions: Optional[float] = None
    taxable_income: Optional[float] = None
    net_profit: Optional[float] = None
    tax_owed: Optional[float] = None
    schedule_items: List[LineItem] = []
    extraction_confidence: float = 0.0
    missing_fields: List[str] = []


# ── Normalization ─────────────────────────────────────────────────
def _remap_income_statement(raw: dict) -> dict:
    rev = raw.get("revenue")
    for alt in ("total_revenue", "net_revenue", "gross_revenue"):
        if alt in raw:
            if not isinstance(rev, dict):
                raw["revenue"] = {"total": raw.pop(alt), "line_items": []}
                rev = raw["revenue"]
            elif rev.get("total") is None:
                rev["total"] = raw.pop(alt)
            else:
                raw.pop(alt, None)
    if isinstance(rev, (int, float)):
        raw["revenue"] = {"total": rev, "line_items": []}
    if "total_expenses" in raw and not raw.get("operating_expenses"):
        raw["operating_expenses"] = {"total": raw.pop("total_expenses"), "line_items": []}
    return raw


def _remap_balance_sheet(raw: dict) -> dict:
    for alt in ("shareholders_equity", "stockholders_equity", "owners_equity"):
        if alt in raw:
            if "equity" not in raw or not isinstance(raw.get("equity"), dict):
                raw["equity"] = raw.pop(alt)
            else:
                se = raw.pop(alt)
                if isinstance(se, dict):
                    for k, v in se.items():
                        if raw["equity"].get(k) is None:
                            raw["equity"][k] = v
    if "total_equity" in raw and isinstance(raw.get("equity"), dict):
        if raw["equity"].get("total_equity") is None:
            raw["equity"]["total_equity"] = raw.pop("total_equity")
    if isinstance(raw.get("equity"), (int, float)):
        raw["equity"] = {"total_equity": raw["equity"]}
    # owner_capital aliases
    eq = raw.get("equity", {})
    if isinstance(eq, dict):
        for alt in ("owner_capital", "owners_capital", "capital"):
            if alt in eq and eq.get("owner_capital") is None:
                eq["owner_capital"] = eq.pop(alt)
    return raw


def _remap_cash_flow(raw: dict) -> dict:
    # Flat legacy fields → nested
    if "investing_net_cash" in raw and not isinstance(raw.get("investing_activities"), dict):
        raw["investing_activities"] = {"line_items": [], "net_cash": raw.pop("investing_net_cash")}
    if "financing_net_cash" in raw and not isinstance(raw.get("financing_activities"), dict):
        raw["financing_activities"] = {"line_items": [], "net_cash": raw.pop("financing_net_cash")}
    for act in ("investing_activities", "financing_activities"):
        if isinstance(raw.get(act), (int, float)):
            raw[act] = {"line_items": [], "net_cash": raw[act]}
        # Move old specific sub-fields into line_items
        if isinstance(raw.get(act), dict):
            a = raw[act]
            known = {"line_items", "net_cash"}
            extra_keys = [k for k in list(a.keys()) if k not in known]
            for k in extra_keys:
                v = a.pop(k)
                if isinstance(v, (int, float)):
                    a.setdefault("line_items", []).append({"label": k.replace("_", " ").title(), "amount": v})
    return raw


def normalize_schema(raw: dict, doc_type: str) -> dict:
    """
    Validate and normalize raw LLM-extracted JSON against the canonical Pydantic schema.
    Extra fields (e.g. `periods` for multi-period docs) are preserved.
    """
    passthrough = {k: v for k, v in raw.items() if k == "periods"}

    _REMAPPERS = {
        "income_statement":    (_remap_income_statement, IncomeStatement),
        "balance_sheet":       (_remap_balance_sheet,    BalanceSheet),
        "cash_flow_statement": (_remap_cash_flow,        CashFlow),
        "tax_summary":         (lambda x: x,             TaxSummary),
    }

    if doc_type not in _REMAPPERS:
        return raw

    remapper, ModelClass = _REMAPPERS[doc_type]
    try:
        remapped = remapper(dict(raw))
        model = ModelClass(**remapped)
        result = model.model_dump()
    except Exception:
        try:
            result = ModelClass().model_dump()
            result["source_file"] = raw.get("source_file", "")
            result["extraction_confidence"] = raw.get("extraction_confidence", 0.0)
            result["missing_fields"] = raw.get("missing_fields", ["all"])
        except Exception:
            return raw

    result.update(passthrough)
    return result


# ── API Request/Response Models ───────────────────────────────────
class AnalyzeResponse(BaseModel):
    session_id: str
    doc_type: str
    schema: dict
    report: str
    pain_points: List[str]
    viz_specs: List[dict]
    missing_fields: List[str]
    extraction_confidence: float

class ChatRequest(BaseModel):
    session_id: str
    question: str
    target_lang: str = "en"

class ChatResponse(BaseModel):
    answer: str
    citations: List[str] = []

class TranslateRequest(BaseModel):
    session_id: str
    target_lang: str

class EvalScores(BaseModel):
    faithfulness: float
    context_relevance: float
    answer_relevance: float
    notes: str = ""
