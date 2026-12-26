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


def _hero_level() -> int:
    """Return the highest spawned hero level from engine_bridge.ENTITY_SOURCES (default 1)."""
    levels = [
        int(src.get("level") or 1)
        for src in engine_bridge.ENTITY_SOURCES.values()
        if src.get("kind") == "hero"
    ]
    return max(levels) if levels else 1


def party_balance(
    session: CampaignSession,
    knowledge: Optional[HumblewoodKnowledge] = None,
) -> Dict[str, Any]:
    """Estimate effective party strength relative to a standard 4-PC book encounter."""
    hero_level = _hero_level()
    comp_entries: List[Dict[str, Any]] = []
    total_companion_cr = 0.0
    companion_pc_equiv = 0.0

    for cid in session.companions:
        comp = get_companion(cid)
        if not comp:
            continue
        cr_val = 0.0
        if knowledge is not None:
            creature = knowledge.get_creature(comp["statblock"])
            if creature and creature.get("cr_value") is not None:
                cr_val = float(creature["cr_value"])
        total_companion_cr += cr_val
        companion_pc_equiv += max(0.5, cr_val)
        comp_entries.append(
            {
                "id": comp["id"],
                "name": comp["name"],
                "cr": cr_val,
            }
        )

    equivalent_pcs = round(1.0 + companion_pc_equiv, 2)
    raw_mult = equivalent_pcs / 4.0
    encounter_multiplier = round(max(0.5, min(2.0, raw_mult)), 2)

    if equivalent_pcs <= 2.0:
        tier = "underpowered"
        guidance = (
            "Scale book encounters DOWN: fewer enemies (roughly half) or lower HP/CR "
            "so a solo/small party isn't overwhelmed."
        )
    elif equivalent_pcs <= 4.75:
        tier = "balanced"
        guidance = "Run book encounters close to standard strength (minor tweaks only)."
    elif equivalent_pcs <= 6.5:
        tier = "strong"
        guidance = (
            "Scale book encounters UP: add 1-2 extra enemies or bump key enemy HP by ~25% "
            "so fights stay tense."
        )
    else:
        tier = "overpowered"
        guidance = (
            "Scale book encounters UP significantly: add 2+ enemies, add a tougher leader, "
            "or bump enemy HP by ~40-50%."
        )

    return {
        "hero_level": hero_level,
        "companion_count": len(comp_entries),
        "companions": comp_entries,
        "total_companion_cr": round(total_companion_cr, 2),
        "equivalent_pcs": equivalent_pcs,
        "encounter_multiplier": encounter_multiplier,
        "tier": tier,
        "guidance": guidance,
    }


def balance_prompt_block(
    session: CampaignSession,
    knowledge: Optional[HumblewoodKnowledge] = None,
) -> str:
    """Concise system-prompt block telling the DM how to scale encounters to the party."""
    b = party_balance(session, knowledge)
    comp_summary = (
        ", ".join(f"{c['name']} (CR {c['cr']:g})" for c in b["companions"])
        if b["companions"]
        else "none"
    )
    return (
        "\n\nENCOUNTER BALANCING (compare to standard 4-PC Humblewood book encounters):\n"
        f"- Hero level: {b['hero_level']} | Companions ({b['companion_count']}): {comp_summary}\n"
        f"- Effective party size: ~{b['equivalent_pcs']:g} PC equivalents "
        f"(multiplier ~{b['encounter_multiplier']}x, tier: {b['tier']})\n"
        f"- Adjustment rule: {b['guidance']}\n"
        "- Adjust enemy counts or starting HP via `adjust_entity_hp` / `spawn_creature` "
        "without announcing the math to the player."
    )

