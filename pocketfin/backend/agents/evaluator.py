"""
Evaluator Agent
Uses a second LLM call as judge to score faithfulness, context relevance,
and answer relevance on a 1-5 scale.
Acceptance threshold: avg >= 3.5/5 across all metrics.
"""
import json
import re
import os
from anthropic import Anthropic

client = Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

EVAL_PROMPT = """You are an impartial evaluator for a financial document AI assistant.
Score the response below on three dimensions (1-5 scale each).

QUERY: {query}

RETRIEVED CONTEXT:
{context}

GENERATED RESPONSE:
{response}

Scoring rubric:
- Faithfulness (1-5): Are ALL claims in the response directly supported by the context?
  5 = every fact is grounded; 1 = major invented facts present
- Context Relevance (1-5): Is the retrieved context relevant to the query?
  5 = highly relevant; 1 = completely off-topic
- Answer Relevance (1-5): Does the response directly and completely address the query?
  5 = fully answers the question; 1 = misses the point entirely

Return ONLY a valid JSON object:
{{"faithfulness": N, "context_relevance": N, "answer_relevance": N, "notes": "brief explanation"}}
"""


def evaluate_response(response: str, context_chunks: list, query: str) -> dict:
    context_text = "\n".join([c["text"] for c in context_chunks[:5]])
    try:
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=200,
            messages=[{
                "role": "user",
                "content": EVAL_PROMPT.format(
                    query=query,
                    context=context_text[:1500],
                    response=response[:1500]
                )
            }]
        )
        raw = resp.content[0].text.strip()
        raw = re.sub(r"```json|```", "", raw).strip()
        scores = json.loads(raw)
        avg = (scores["faithfulness"] + scores["context_relevance"] + scores["answer_relevance"]) / 3
        scores["average"] = round(avg, 2)
        scores["passes_threshold"] = avg >= 3.5
        return scores
    except Exception as e:
        return {
            "faithfulness": 0, "context_relevance": 0, "answer_relevance": 0,
            "average": 0, "passes_threshold": False, "notes": f"Eval failed: {e}"
        }
