"""
ai_client.py — optional upgrade path
=====================================
The base project's chat engine (`app.py: interpret()` / `generate_reply()`)
is fully rule-based so the whole app runs offline with zero API keys.

If you want real LLM-powered, open-ended conversation for messages the
rule-based engine doesn't recognize, set the ANTHROPIC_API_KEY environment
variable and install the `anthropic` package:

    pip install anthropic
    export ANTHROPIC_API_KEY=sk-ant-...

Then `AI_ENABLED` will automatically become True and unmatched chat
messages will be routed to Claude, grounded with the user's current
month's finance summary as context.
"""

import os
import json

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
AI_ENABLED = bool(ANTHROPIC_API_KEY)

_client = None
if AI_ENABLED:
    try:
        import anthropic
        _client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    except ImportError:
        AI_ENABLED = False


def get_ai_reply(message: str, context: dict) -> str:
    """
    Send an unmatched chat message to Claude, along with the user's
    current finance summary as grounding context, and return the reply text.
    """
    if not AI_ENABLED or _client is None:
        return ("AI fallback isn't configured. Set ANTHROPIC_API_KEY and "
                "install the anthropic package to enable free-form chat.")

    system_prompt = (
        "You are Digital Finance AI, a helpful personal finance assistant. "
        "Answer concisely and only use the financial context provided below; "
        "do not invent numbers. Financial context for this month: "
        f"{json.dumps(context)}"
    )

    try:
        response = _client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=300,
            system=system_prompt,
            messages=[{"role": "user", "content": message}],
        )
        return "".join(
            block.text for block in response.content if block.type == "text"
        ).strip()
    except Exception as e:
        return f"AI request failed: {e}"
