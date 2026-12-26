"""Configuration for the Gemini Humblewood Dungeon Master."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(REPO_ROOT / ".env")

SUPPORTED_MODELS: List[Dict[str, str]] = [
    {
        "id": "gemini-4-hydrogen",
        "label": "Gemini 4 Hydrogen (Recommended — fast & efficient)",
        "default_thinking_level": "low",
    },
    {
        "id": "gemini-3.5-flash-lite",
        "label": "Gemini 3.5 Flash-Lite (Lowest cost)",
        "default_thinking_level": "minimal",
    },
    {
        "id": "gemini-helium",
        "label": "Gemini Helium (Hydrogen successor)",
        "default_thinking_level": "low",
    },
]

DEFAULT_THINKING_BY_MODEL: Dict[str, str] = {
    m["id"]: m["default_thinking_level"] for m in SUPPORTED_MODELS
}

VALID_THINKING_LEVELS = {"minimal", "low", "medium", "high"}


@dataclass
class DMConfig:
    """Runtime settings for the Gemini DM, loaded from environment / .env."""

    api_key: Optional[str] = field(
        default_factory=lambda: os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or None
    )
    model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-4-hydrogen"))
    thinking_level: str = field(
        default_factory=lambda: (os.getenv("GEMINI_THINKING_LEVEL") or "low").lower()
    )
    max_output_tokens: int = field(
        default_factory=lambda: int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "1024"))
    )
    max_history_messages: int = field(
        default_factory=lambda: int(os.getenv("GEMINI_MAX_HISTORY_MESSAGES", "24"))
    )
    journal_model: str = field(
        default_factory=lambda: os.getenv("JOURNAL_MODEL", "gemini-3.5-flash-lite")
    )
    journal_every_turns: int = field(
        default_factory=lambda: int(os.getenv("JOURNAL_EVERY_TURNS", "4"))
    )
    journal_read_every_turns: int = field(
        default_factory=lambda: int(os.getenv("JOURNAL_READ_EVERY_TURNS", "15"))
    )
    max_tool_rounds: int = 6

    def resolve_api_key(self, override_key: Optional[str] = None) -> Optional[str]:
        if override_key and override_key.strip():
            return override_key.strip()
        return self.api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or None

    def normalize_thinking_level(self, model: str, level: Optional[str] = None) -> str:
        chosen = (level or self.thinking_level or "").lower().strip()
        if chosen in VALID_THINKING_LEVELS:
            return chosen
        return DEFAULT_THINKING_BY_MODEL.get(model, "low")
