"""Shared Claude (Anthropic) client + helpers.

Imports the SDK lazily so the module is safe to import even if the user hasn't
configured their API key.
"""
from __future__ import annotations

import logging
from typing import Optional

from anthropic import Anthropic, APIError

from config import settings

logger = logging.getLogger("neupro.ai")


def get_client() -> Optional[Anthropic]:
    """Return a configured Anthropic client, or None if the key is missing."""
    if not settings.has_anthropic_key:
        return None
    return Anthropic(api_key=settings.anthropic_api_key)


def call_claude(
    system: str,
    user_text: str,
    max_tokens: int = 1500,
    temperature: float = 0.2,
) -> str:
    """Call Claude with a single user message; return the assistant's text.

    Raises RuntimeError on missing key (friendly message) or API error.
    """
    client = get_client()
    if client is None:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not configured. Set it in .env to enable AI analysts."
        )
    try:
        resp = client.messages.create(
            model=settings.claude_model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=[{"role": "user", "content": user_text}],
        )
    except APIError as exc:
        logger.exception("Claude API call failed")
        raise RuntimeError(f"Claude API error: {exc}")

    parts = [b.text for b in (resp.content or []) if getattr(b, "type", None) == "text"]
    if not parts:
        raise RuntimeError("Claude returned no text content.")
    return "\n".join(parts)
