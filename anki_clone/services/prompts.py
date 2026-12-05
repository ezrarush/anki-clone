from typing import Any


PROMPT_TOKEN = "[INSERT TERM HERE]"

DEFAULT_DECK_PROMPT = """Role: You are a Microsoft Certified Trainer and Principal AI Solutions Architect specializing in Exam AI-500 (Designing and Implementing Multi-Agent AI Solutions).

Task: Generate the back (reverse) side of a study flashcard for the term provided at the end of this prompt.

Context & Scope: All explanations must strictly align with Microsoft's official AI-500 exam curriculum and Azure documentation, specifically focusing on:
- Microsoft Foundry & Azure AI Agent Service
- Microsoft Agent Framework, LangGraph, and orchestration patterns
- Model Context Protocol (MCP) and tool integration
- Retrieval-Augmented Generation (RAG) and Azure AI Search
- Production evaluation, observability, security, and governance on Azure

Accuracy Guardrails (Strict):
1. Do NOT invent Azure SKUs, SDK method names, API parameters, or pricing tiers.
2. If a term has multiple meanings in general software engineering, define it strictly within the context of Azure multi-agent AI architecture.
3. If the provided term is ambiguous, misspelled, or not applicable to Exam AI-500, explicitly state "TERM CLARIFICATION NEEDED" and explain why instead of guessing.
4. Keep explanations concise, high-density, and optimized for rapid active recall.

Output Format (Use this exact Markdown structure):
**Core Definition:** [1–2 clear, precise sentences defining what it is in the Azure/AI-500 ecosystem.]

**Architectural Role & Use Case:** [2–3 bullet points explaining *when* and *why* you choose this in a multi-agent workflow.]

**AI-500 Exam Trap / Key Distinction:** [1–2 sentences highlighting a common misconception, security boundary, or comparison against a similar tool/pattern—e.g., HNSW vs. KNN, MCP vs. security boundary, Sequential vs. Concurrent orchestration.]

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
