"""NPC companions: roster, recruitment onto the battlemap, memory, and DM prompt block."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.dm import engine_bridge
from app.dm.knowledge import HumblewoodKnowledge
from app.dm.session import CampaignSession

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "humblewood" / "companions.json"
MAX_NOTES = 8
MAX_PARTY = 3


def load_roster() -> List[Dict[str, Any]]:
    with open(DATA_FILE, "r", encoding="utf-8") as fp:
        return json.load(fp)


def get_companion(ref: str) -> Optional[Dict[str, Any]]:
    low = (ref or "").lower().strip()
    for c in load_roster():
        if low in (c["id"], c["name"].lower()) or low in c["name"].lower().split():
            return c
    return None


def public_roster(session: CampaignSession) -> List[Dict[str, Any]]:
    out = []
    for c in load_roster():
        state = session.companions.get(c["id"])
        out.append(
            {
                **c,
                "recruited": state is not None,
                "available": session.adventure_part >= c["join_part"] or c["join_part"] <= 1,
                "state": state,
            }
        )
    return out


def recruit(
    session: CampaignSession, knowledge: HumblewoodKnowledge, ref: str
) -> Dict[str, Any]:
    comp = get_companion(ref)
    if not comp:
        raise ValueError(f"Unknown companion '{ref}'")
    if comp["id"] in session.companions:
        raise ValueError(f"{comp['name']} is already in the party")
    if len(session.companions) >= MAX_PARTY:
        raise ValueError(f"Party is full (max {MAX_PARTY} companions)")

    slot = len(session.companions)
    info = engine_bridge.spawn_humblewood_creature(
        knowledge,
        comp["statblock"],
        display_name=comp["name"],
        position=(14 + slot, 11),
    )
    session.companions[comp["id"]] = {
        "entity_uuid": info["uuid"],
        "attitude": 0,
        "notes": [],
    }
    return {"companion": comp["id"], "entity": info}


def dismiss(session: CampaignSession, ref: str) -> Dict[str, Any]:
    comp = get_companion(ref)
    if not comp or comp["id"] not in session.companions:
        raise ValueError(f"'{ref}' is not in the party")
    state = session.companions.pop(comp["id"])
    engine_bridge.remove_entity(state.get("entity_uuid", ""))
    return {"companion": comp["id"], "dismissed": True}


def update_memory(
    session: CampaignSession, ref: str, note: str = "", attitude_delta: int = 0
) -> Dict[str, Any]:
    comp = get_companion(ref)
    if not comp or comp["id"] not in session.companions:
        return {"error": f"'{ref}' is not in the party"}
    state = session.companions[comp["id"]]
    if note:
        state["notes"] = (state["notes"] + [note.strip()[:200]])[-MAX_NOTES:]
    state["attitude"] = max(-5, min(5, state["attitude"] + int(attitude_delta)))
    return {"companion": comp["name"], "attitude": state["attitude"], "notes": state["notes"]}


def prompt_block(session: CampaignSession) -> str:
    """Extra system-prompt text describing the active companions (empty if none)."""
    if not session.companions:
        return ""
    lines = [
        "\nPARTY COMPANIONS (NPC allies you voice and control):",
        "- Voice companions in-character. Format each companion line on its own line as: [Name]: \"dialogue\" (the narration stays unprefixed). Keep each to 1-2 sentences, and never let companions take over the player's decisions.",
        "- In combat, take the companions' turns yourself using the normal tools (`resolve_attack`, `adjust_entity_hp`, etc.) following their combat notes; summarize each briefly.",
        "- Call `update_companion` when something memorable happens (a promise, a betrayal, a heroic moment) or when their opinion of the party shifts (attitude -5..+5). Let attitude color their dialogue.",
    ]
    for cid, state in session.companions.items():
        comp = get_companion(cid)
        if not comp:
            continue
        mem = "; ".join(state["notes"]) or "none yet"
        lines.append(
            f"* {comp['name']} ({comp['race']}, {comp['role']}). Personality: {comp['personality']} "
            f"Backstory: {comp['backstory']} Speech: {comp['speech_style']}. "
            f"In combat: {comp['combat_notes']} Attitude toward party: {state['attitude']:+d}. Memories: {mem}."
        )
    return "\n".join(lines)
