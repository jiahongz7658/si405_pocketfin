"""
Viz Builder Tool
Generates Chart.js-compatible specs from extracted financial schema.
"""
from typing import Optional


def build_viz_specs(schema: dict, doc_type: str) -> list:
    specs = []

    if doc_type == "income_statement":
        specs.append(_revenue_vs_expenses(schema))
        specs.append(_expense_breakdown(schema))
        specs.append(_profit_waterfall(schema))

    elif doc_type == "balance_sheet":
        specs.append(_assets_vs_liabilities(schema))

    elif doc_type == "cash_flow_statement":
        specs.append(_cash_flow_summary(schema))

    return [s for s in specs if s is not None]


def _revenue_vs_expenses(s: dict) -> Optional[dict]:
    rev = _get(s, "revenue.total")
    cogs = _get(s, "cost_of_goods_sold")
    opex = _get(s, "operating_expenses.total")
    net = _get(s, "net_income")
    if not any([rev, cogs, opex, net]):
        return None
    return {
        "chart_type": "bar",
        "title": "Revenue vs. Expenses",
        "data": {
            "labels": ["Revenue", "Cost of Goods Sold", "Operating Expenses", "Net Income"],
            "datasets": [{
                "label": "Amount ($)",
                "data": [rev or 0, cogs or 0, opex or 0, net or 0],
                "backgroundColor": ["#34d399", "#f87171", "#fb923c", "#60a5fa"],
            }]
        },
        "options": {"responsive": True, "plugins": {"legend": {"display": False}}}
    }


def _expense_breakdown(s: dict) -> Optional[dict]:
    items = _get(s, "operating_expenses.line_items") or []
    if not items:
        return None
    labels = [i.get("label", "Other") for i in items]
    values = [i.get("amount", 0) for i in items]
    colors = ["#818cf8", "#34d399", "#fb923c", "#f472b6", "#facc15", "#38bdf8"]
    return {
        "chart_type": "doughnut",
        "title": "Expense Breakdown",
        "data": {
            "labels": labels,
            "datasets": [{
                "data": values,
                "backgroundColor": colors[:len(labels)],
            }]
        },
        "options": {"responsive": True}
    }


def _profit_waterfall(s: dict) -> Optional[dict]:
    rev = _get(s, "revenue.total") or 0
    cogs = _get(s, "cost_of_goods_sold") or 0
    opex = _get(s, "operating_expenses.total") or 0
    net = _get(s, "net_income") or 0
    return {
        "chart_type": "bar",
        "title": "Profit Waterfall",
        "data": {
            "labels": ["Revenue", "- COGS", "- OpEx", "Net Income"],
            "datasets": [{
                "label": "Amount ($)",
                "data": [rev, -cogs, -opex, net],
                "backgroundColor": ["#34d399", "#f87171", "#fb923c", "#60a5fa"],
            }]
        },
        "options": {"responsive": True, "plugins": {"legend": {"display": False}}}
    }


def _assets_vs_liabilities(s: dict) -> Optional[dict]:
    assets = _get(s, "assets.total_assets")
    liabilities = _get(s, "liabilities.total_liabilities")
    equity = _get(s, "equity.total_equity")
    if not any([assets, liabilities, equity]):
        return None
    return {
        "chart_type": "bar",
        "title": "Assets vs. Liabilities & Equity",
        "data": {
            "labels": ["Total Assets", "Total Liabilities", "Total Equity"],
            "datasets": [{
                "label": "Amount ($)",
                "data": [assets or 0, liabilities or 0, equity or 0],
                "backgroundColor": ["#60a5fa", "#f87171", "#34d399"],
            }]
        },
        "options": {"responsive": True}
    }


def _cash_flow_summary(s: dict) -> Optional[dict]:
    ops = _get(s, "operating_activities.net_cash")
    inv = _get(s, "investing_net_cash")
    fin = _get(s, "financing_net_cash")
    if not any([ops, inv, fin]):
        return None
    return {
        "chart_type": "bar",
        "title": "Cash Flow Summary",
        "data": {
            "labels": ["Operations", "Investing", "Financing"],
            "datasets": [{
                "label": "Net Cash ($)",
                "data": [ops or 0, inv or 0, fin or 0],
                "backgroundColor": ["#34d399", "#fb923c", "#818cf8"],
            }]
        },
        "options": {"responsive": True}
    }


def _get(d: dict, path: str):
    """Safely get nested dict value by dot path. For multi-period schemas,
    each leaf may be {january: X, april: X}; we return the last period's value."""
    keys = path.split(".")
    val = d
    for k in keys:
        if isinstance(val, dict):
            val = val.get(k)
        else:
            return None
    # If the result is a period-keyed dict, resolve to the latest period scalar
    if isinstance(val, dict):
        periods = d.get("periods", [])
        if isinstance(periods, list) and periods:
            last = str(periods[-1]).lower()
            if last in val:
                return val[last]
        # fallback: last numeric value in the dict
        nums = [v for v in val.values() if isinstance(v, (int, float))]
        return nums[-1] if nums else None
    return val
