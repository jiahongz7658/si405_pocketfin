"""
Translator Agent
Translates report text to target language while preserving meaning,
citations, numbers, and reading level.
"""
import os
from anthropic import Anthropic

client = Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

LANGUAGE_NAMES = {
    "en": "English",
    "es": "Spanish",
    "zh": "Simplified Chinese",
    "fr": "French",
    "ar": "Arabic",
    "hi": "Hindi",
    "pt": "Brazilian Portuguese",
    "vi": "Vietnamese",
}

TRANSLATE_PROMPT = """Translate the following financial summary from English into {language}.

Rules:
1. Preserve the exact meaning — do not simplify or add information.
2. Keep the same plain, simple reading level as the original (~8th grade).
3. Keep all numbers, dollar amounts ($), percentages, and citation tags exactly as written.
   Example: [SOURCE: file.pdf | revenue.total | page 1] must stay exactly the same.
4. Keep the disclaimer paragraph at the end and translate it fully.
5. If a financial term has no direct translation, use the English term and add
   a brief plain-language explanation in parentheses.
6. Maintain the same section headings and structure.

Text to translate:
{text}
"""


def translate_report(text: str, target_lang: str) -> str:
    if target_lang == "en" or target_lang not in LANGUAGE_NAMES:
        return text

    language = LANGUAGE_NAMES[target_lang]
    try:
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2000,
            messages=[{
                "role": "user",
                "content": TRANSLATE_PROMPT.format(language=language, text=text)
            }]
        )
        return resp.content[0].text.strip()
    except Exception as e:
        return f"[Translation failed: {e}]\n\n{text}"


def translate_pain_points(pain_points: list, target_lang: str) -> list:
    if target_lang == "en" or not pain_points:
        return pain_points
    translated = []
    for point in pain_points:
        translated.append(translate_report(point, target_lang))
    return translated
