"""Campaign session state and lightweight JSON persistence for the Gemini DM."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.dm.config import REPO_ROOT

DEFAULT_SCENE: Dict[str, Any] = {
    "type": "map",
    "id": "world",
    "name": "World",
    "file": "/humblewood/maps/World-Map.png",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class CampaignSession:
    """Holds chat transcript, active Humblewood visual scene, model settings, and token usage."""

    session_id: str = field(default_factory=lambda: uuid4().hex[:10])
    model: str = "gemini-4-hydrogen"
    thinking_level: str = "low"
    current_location: str = "Meadowfen"
    adventure_part: int = 1
    active_scene: Dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_SCENE))
    active_spell_gif: Optional[Dict[str, Any]] = None
    # Rolling bullet-point markdown baseline of the campaign (see app/dm/journal.py)
    journal: str = ""
    journal_last_injected: Optional[int] = None  # user-turn number when the DM last re-read it
    journal_cursor: int = 0  # index into `messages` already folded into the journal
    # companion id -> {entity_uuid, attitude, notes}
    companions: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    messages: List[Dict[str, Any]] = field(default_factory=list)
    # In-memory Gemini types.Content objects (preserves thought signatures across turns)
    gemini_contents: List[Any] = field(default_factory=list)
    usage: Dict[str, int] = field(
        default_factory=lambda: {
            "prompt_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "turns": 0,
        }
    )
    save_dir: Path = field(default_factory=lambda: REPO_ROOT / "data" / "campaigns")

    def add_message(
        self,
        role: str,
        text: str,
        tool_events: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        entry: Dict[str, Any] = {
            "role": role,
            "text": text,
            "tool_events": tool_events or [],
            "scene": dict(self.active_scene),
            "timestamp": utc_now_iso(),
        }
        self.messages.append(entry)
        return entry

    def record_usage(
        self, prompt_tokens: int = 0, output_tokens: int = 0, total_tokens: int = 0
    ) -> None:
        self.usage["prompt_tokens"] += int(prompt_tokens or 0)
        self.usage["output_tokens"] += int(output_tokens or 0)
        computed_total = int(total_tokens or (prompt_tokens + output_tokens))
        self.usage["total_tokens"] += computed_total

    def trim_history(self, max_messages: int) -> None:
        if max_messages <= 0:
            return
        if len(self.gemini_contents) > max_messages:
            # Trim from the front while ensuring we start on a plain user turn
            cut = len(self.gemini_contents) - max_messages
            trimmed = self.gemini_contents[cut:]
            while trimmed:
                first = trimmed[0]
                role = getattr(first, "role", None) or (first.get("role") if isinstance(first, dict) else None)
                parts = getattr(first, "parts", None) or []
                has_fn_resp = any(getattr(p, "function_response", None) for p in parts)
                if role == "user" and not has_fn_resp:
                    break
                trimmed.pop(0)
            self.gemini_contents = trimmed

    def to_public_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "model": self.model,
            "thinking_level": self.thinking_level,
            "current_location": self.current_location,
            "adventure_part": self.adventure_part,
            "active_scene": dict(self.active_scene),
            "active_spell_gif": dict(self.active_spell_gif) if self.active_spell_gif else None,
            "companions": {k: dict(v) for k, v in self.companions.items()},
            "journal": self.journal,
            "journal_cursor": self.journal_cursor,
            "messages": list(self.messages),
            "usage": dict(self.usage),
        }

    def save(self) -> Path:
        self.save_dir.mkdir(parents=True, exist_ok=True)
        path = self.save_dir / f"{self.session_id}.json"
        with open(path, "w", encoding="utf-8") as fp:
            json.dump(self.to_public_dict(), fp, indent=2)
        return path
