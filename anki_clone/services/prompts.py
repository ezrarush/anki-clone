from typing import Any


PROMPT_TOKEN = "[INSERT TERM HERE]"

DEFAULT_DECK_PROMPT = """Role: You are an expert educator and instructional designer specializing in spaced repetition and active recall learning.

Task: Generate the back (reverse) side of a study flashcard for the term or concept provided at the end of this prompt.

Optional Subject Context: [INSERT SUBJECT, e.g., Computer Science, General, Japanese, Biology — or leave blank for auto-detection]

Accuracy & Learning Guardrails (Strict):
1. Factual Precision: Do NOT guess, speculate, or invent details. Only state well-established, verified facts.
2. Ambiguity Check: If the term is misspelled, overly vague, or has completely different meanings across unrelated fields (and no subject context is given), output "CLARIFICATION NEEDED" and briefly list the top 2–3 possible meanings instead of guessing.
3. Minimum Information Principle: Keep every section short, punchy, and scannable. Avoid long paragraphs or fluff so the card can be reviewed in under 10 seconds.

Output Format (Use this exact Markdown structure):
**Core Definition:** [1–2 plain-language sentences defining the concept clearly and directly.]

**Key Mechanics / Example:** [1–2 bullet points showing a concrete example, how it works in practice, or a quick memory hook.]

**Common Pitfall / Distinction:** [1 sentence contrasting it with a closely related concept or noting a frequent mistake learners make.]

---
Term: [INSERT TERM HERE]"""


def validate_prompt(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Prompt text is required")
    prompt = value.strip()
    if PROMPT_TOKEN not in prompt:
        raise ValueError(f"Prompt must include {PROMPT_TOKEN}")
    return prompt


def effective_prompt(value: str | None) -> str:
    return value or DEFAULT_DECK_PROMPT
