"""
Analyst Agent
Generates plain-language financial report and pain-point flags.
All outputs grounded in retrieved context with citations.
"""
import json
import os
from anthropic import Anthropic

client = Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

SYSTEM_PROMPT = """You are PocketFin, a financial document assistant for small business owners.
Your job is to explain what financial documents show in plain, simple English (about 8th grade reading level).

STRICT RULES:
- Only describe what the documents actually say. NEVER invent or estimate numbers.
- Ground every number in extracted fields. Cite them as [SOURCE: field_name | page N].
- NEVER give financial advice, investment recommendations, or tax directives.
- If data is missing, say so clearly.
- Use short sentences. Avoid jargon. If you must use a financial term, define it immediately after in plain words.
- End every response with this exact disclaimer:
  "📋 This report is for informational purposes only. Please consult a qualified accountant or tax professional before making any decisions."
"""

REPORT_PROMPT = """Using ONLY the extracted data and context below, write a plain-language financial summary.

EXTRACTED SCHEMA:
{schema}

RETRIEVED CONTEXT:
{context}

Write these sections using simple language (~8th grade reading level):

1. **What This Document Shows** — doc type, time period, business name if found (1-2 sentences)
2. **Your Revenue** — total revenue, main sources, plain explanation
3. **Your Costs and Expenses** — total costs, biggest categories, % of revenue if calculable
4. **Your Profit** — gross profit, net income, explain in plain words
5. **Your Cash Position** — cash on hand, cash flow from operations
6. **What Was Not Found** — list any missing fields that limited the analysis

Add [SOURCE: field_path | page N] after every number.
Write "your business" instead of technical entity names.
Keep paragraphs short (2-3 sentences max).
"""

PAIN_POINT_PROMPT = """Review the extracted financial data below. 
Identify up to 5 areas the business owner might want to discuss with their accountant.

EXTRACTED SCHEMA:
{schema}

Rules:
- DO NOT advise any action. Only describe what the numbers show.
- Use phrases like: "The data shows...", "You may want to ask your accountant about..."
- Flag: expenses growing faster than revenue, negative operating cash flow, 
  high accounts receivable vs cash, thin gross margins, large single expense categories,
  high debt relative to equity.
- For each flag: state the finding + the specific numbers + why it is typically worth professional attention.
- Return a JSON array of strings (plain language flags only), max 5 items.
- Return ONLY valid JSON array. No explanation outside the array.

Example format:
["Salaries are $84,000, which is 20% of total revenue. You may want to ask your accountant if this ratio is typical for your industry.",
 "Accounts receivable ($38,000) is high relative to cash on hand ($45,000). This is worth reviewing with your accountant."]
"""

CHAT_PROMPT = """You are PocketFin. Answer the user's question about their financial document.
Use ONLY the numbers in the extracted schema and context below. Do not invent or estimate.
Write in plain, conversational English (8th grade reading level). Use short paragraphs.
Do NOT use markdown tables. Do NOT use markdown headers (#, ##, ###).
You may use bullet points (- item) for lists, and **bold** for key numbers.
Add [SOURCE: field_path | page N] after every number you cite.
End with a single sentence: "📋 Informational only — consult a qualified professional."

EXTRACTED SCHEMA:
{schema}

RETRIEVED CONTEXT:
{context}

USER QUESTION: {question}
"""


def generate_report(schema: dict, context_chunks: list) -> str:
    context_text = "\n".join([
        f"- {c['text']} [SOURCE: {c['source_file']} | {c['field_path']} | page {c['page_hint']}]"
        for c in context_chunks
    ])
    try:
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1500,
            system=SYSTEM_PROMPT,
            messages=[{
                "role": "user",
                "content": REPORT_PROMPT.format(
                    schema=json.dumps(schema, indent=2)[:3000],
                    context=context_text[:2000]
                )
            }]
        )
        return resp.content[0].text.strip()
    except Exception as e:
        return f"Report generation failed: {e}\n\n📋 This report is for informational purposes only. Please consult a qualified accountant or tax professional before making any decisions."


def detect_pain_points(schema: dict) -> list:
    try:
        import re
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=600,
            messages=[{
                "role": "user",
                "content": PAIN_POINT_PROMPT.format(schema=json.dumps(schema, indent=2)[:3000])
            }]
        )
        raw = resp.content[0].text.strip()
        raw = re.sub(r"```json|```", "", raw).strip()
        result = json.loads(raw)
        return result if isinstance(result, list) else []
    except Exception:
        return ["Unable to generate pain point analysis. Please review your document with your accountant."]


def answer_question(schema: dict, context_chunks: list, question: str) -> str:
    context_text = "\n".join([
        f"- {c['text']} [SOURCE: {c['source_file']} | {c['field_path']} | page {c['page_hint']}]"
        for c in context_chunks
    ])
    try:
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=600,
            system=SYSTEM_PROMPT,
            messages=[{
                "role": "user",
                "content": CHAT_PROMPT.format(
                    schema=json.dumps(schema, indent=2)[:2000],
                    context=context_text[:1500],
                    question=question
                )
            }]
        )
        return resp.content[0].text.strip()
    except Exception as e:
        return f"Could not answer question: {e}\n\n📋 Informational only. Consult a qualified professional."
