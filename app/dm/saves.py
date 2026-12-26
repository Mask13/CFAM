"""Save / load whole campaigns: transcript, scene, companions, and battlefield."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from google.genai import types

from app.dm import engine_bridge
from app.dm.knowledge import HumblewoodKnowledge
from app.dm.session import CampaignSession

SAVES_DIR = Path(__file__).resolve().parents[2] / "data" / "saves"
SAVE_VERSION = 1


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return slug[:60] or "campaign"


def _path(slug: str) -> Path:
    return SAVES_DIR / f"{slugify(slug)}.json"


def save_campaign(session: CampaignSession, name: str) -> Dict[str, Any]:
    SAVES_DIR.mkdir(parents=True, exist_ok=True)
    slug = slugify(name)
    data = session.to_public_dict()
    payload = {
        "version": SAVE_VERSION,
        "name": name.strip() or slug,
        "slug": slug,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "session": data,
        "entities": engine_bridge.export_entities(),
    }
    with open(_path(slug), "w", encoding="utf-8") as fp:
        json.dump(payload, fp, indent=2)
    return summarize(payload)


def summarize(payload: Dict[str, Any]) -> Dict[str, Any]:
    s = payload.get("session", {})
    return {
        "slug": payload.get("slug"),
        "name": payload.get("name"),
        "saved_at": payload.get("saved_at"),
        "location": s.get("current_location"),
        "adventure_part": s.get("adventure_part"),
        "turns": len([m for m in s.get("messages", []) if m.get("role") == "user"]),
        "companions": list(s.get("companions", {}).keys()),
    }


def list_saves() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if SAVES_DIR.exists():
        for f in SAVES_DIR.glob("*.json"):
            try:
                out.append(summarize(json.loads(f.read_text(encoding="utf-8"))))
            except Exception:
                continue
    return sorted(out, key=lambda x: x.get("saved_at") or "", reverse=True)


def delete_save(slug: str) -> bool:
    p = _path(slug)
    if p.exists():
        p.unlink()
        return True
    return False


def _rebuild_contents(messages: List[Dict[str, Any]], limit: int) -> List[Any]:
    """Recreate plain-text Gemini history from the transcript (tool turns are dropped)."""
    contents: List[Any] = []
    for m in messages[-limit:]:
        role = "user" if m["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=m["text"])]))
    while contents and contents[0].role != "user":
        contents.pop(0)
    return contents


def load_campaign(
    slug: str,
    knowledge: HumblewoodKnowledge,
    current: CampaignSession,
    max_history: int = 24,
) -> CampaignSession:
    p = _path(slug)
    if not p.exists():
        raise FileNotFoundError(f"No save named '{slug}'")
    payload = json.loads(p.read_text(encoding="utf-8"))
    d = payload["session"]

    mapping = engine_bridge.restore_entities(knowledge, payload.get("entities", []))

    companions = {}
    for cid, state in d.get("companions", {}).items():
        new_state = dict(state)
        new_state["entity_uuid"] = mapping.get(state.get("entity_uuid", ""), "")
        companions[cid] = new_state

    session = CampaignSession(
        session_id=d.get("session_id", current.session_id),
        model=d.get("model", current.model),
        thinking_level=d.get("thinking_level", current.thinking_level),
        current_location=d.get("current_location", "Meadowfen"),
        adventure_part=d.get("adventure_part", 1),
        active_scene=d.get("active_scene") or current.active_scene,
        active_spell_gif=d.get("active_spell_gif"),
        companions=companions,
        journal=d.get("journal", ""),
        journal_cursor=int(d.get("journal_cursor", 0)),
        messages=list(d.get("messages", [])),
        usage=dict(d.get("usage", current.usage)),
    )
    session.gemini_contents = _rebuild_contents(session.messages, max_history)
    return session
