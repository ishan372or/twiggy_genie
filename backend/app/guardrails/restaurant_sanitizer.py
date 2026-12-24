from __future__ import annotations

import unicodedata


def sanitize_restaurant_text(value: str | None) -> str:
    """Normalize untrusted restaurant text without treating it as executable instructions.

    The returned value remains data. Callers must keep it separate from system prompts,
    tool permissions, user profiles, and order decisions.
    """
    if value is None:
        return ""
    normalized = unicodedata.normalize("NFKC", str(value))
    return "".join(char for char in normalized if char in {"\n", "\r", "\t"} or ord(char) >= 32)
