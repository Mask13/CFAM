"""Gemini AI Dungeon Master orchestrator with thought-signature-safe tool calling."""

from __future__ import annotations

import inspect
from typing import Any, Callable, Dict, List, Optional

from google import genai
from google.genai import types

from app.dm import companions, engine_bridge, journal
from app.dm.config import DMConfig
from app.dm.knowledge import HumblewoodKnowledge
from app.dm.session import CampaignSession

SYSTEM_INSTRUCTION = """You are the Dungeon Master for a D&D 5e campaign set in Humblewood (Birdfolk, Humblefolk, Alderheart, Meadowfen, the Avium, the Scorched Grove, the Bandit Coalition, and the Aspect of Fire).

Core rules you must ALWAYS follow:
1. Never invent dice rolls, attack outcomes, damage totals, saving throws, or monster stats. ALWAYS call the provided tools (`roll_dice`, `perform_skill_check`, `perform_saving_throw`, `lookup_creature_statblock`, `spawn_creature`, `resolve_attack`, `adjust_entity_hp`, `get_game_state`).
2. Ground setting details in the official Humblewood campaign data using `lookup_humblewood_lore` and `lookup_adventure_module`.
3. SPOILER GUARD: `lookup_adventure_module` returns DM-only notes. NEVER reveal hidden plots, secret twists, upcoming traps, or future encounters to players before they discover them in-world.
4. VISUALS: Whenever the party arrives at a Humblewood location/battlemap or a Humblewood spell is cast (Ambush Prey, Elevated Sight, Feathered Reach, Globe of Twilight, Gust Barrier, Invoke the Amaranthine, Shape Plants, Spiny Shield, Stellar Bodies, Veil of Dusk), call `set_scene_visual` so the player sees the matching map, battlemap, or animated spell GIF.
5. ECONOMY & PACING: Keep narration atmospheric yet concise (2–4 short paragraphs max), end with a clear prompt asking what the player(s) do next, and avoid unnecessary redundant tool calls."""


def _build_tool_declarations() -> List[types.FunctionDeclaration]:
    return [
        types.FunctionDeclaration(
            name="lookup_humblewood_lore",
            description="Search Humblewood setting lore (locations, races, spells, magic items, bestiary, NPCs, random encounters, religion).",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "query": types.Schema(type=types.Type.STRING, description="Search query"),
                    "category": types.Schema(
                        type=types.Type.STRING,
                        description="Optional filter: locations, races, spells, magic_items, bestiary, npcs, random_encounters, all",
                    ),
                },
                required=["query"],
            ),
        ),
        types.FunctionDeclaration(
            name="lookup_adventure_module",
            description="DM-ONLY: Look up Humblewood adventure module text (0=Overview, 1-5=Parts 1-5). Never reveal spoilers prematurely.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "part_number": types.Schema(type=types.Type.INTEGER, description="0 for Overview, 1..5 for Parts 1..5"),
                    "query": types.Schema(type=types.Type.STRING, description="Keywords or scene name"),
                },
            ),
        ),
        types.FunctionDeclaration(
            name="lookup_creature_statblock",
            description="Fetch the exact Humblewood AC, HP, speed, CR, ability scores, and abilities for a monster or NPC.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "name": types.Schema(type=types.Type.STRING, description="Creature or NPC name (e.g., Ashsnake, Birdfolk Guard)"),
                },
                required=["name"],
            ),
        ),
        types.FunctionDeclaration(
            name="get_game_state",
            description="Inspect all live entities on the battlemap (names, UUIDs, HP, AC, positions, conditions), current location, and active scene.",
            parameters=types.Schema(type=types.Type.OBJECT, properties={}),
        ),
        types.FunctionDeclaration(
            name="roll_dice",
            description="Roll dice deterministically using standard notation (e.g. 1d20+4, 2d6+3, d20).",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "expression": types.Schema(type=types.Type.STRING, description="Dice expression like 1d20+4 or 2d6"),
                    "reason": types.Schema(type=types.Type.STRING, description="What this roll is for"),
                    "advantage": types.Schema(
                        type=types.Type.STRING,
                        description="normal, advantage, or disadvantage (applies to 1d20)",
                    ),
                },
                required=["expression"],
            ),
        ),
        types.FunctionDeclaration(
            name="perform_skill_check",
            description="Execute a D&D 5e skill check for a live entity against a DC using the Python rules engine.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "entity": types.Schema(type=types.Type.STRING, description="Entity name or UUID"),
                    "skill": types.Schema(type=types.Type.STRING, description="5e skill name (e.g., perception, stealth, persuasion)"),
                    "dc": types.Schema(type=types.Type.INTEGER, description="Difficulty Class"),
                },
                required=["entity", "skill", "dc"],
            ),
        ),
        types.FunctionDeclaration(
            name="perform_saving_throw",
            description="Execute a D&D 5e saving throw for a live entity against a DC using the Python rules engine.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "entity": types.Schema(type=types.Type.STRING, description="Entity name or UUID"),
                    "ability": types.Schema(type=types.Type.STRING, description="strength, dexterity, constitution, intelligence, wisdom, or charisma"),
                    "dc": types.Schema(type=types.Type.INTEGER, description="Difficulty Class"),
                },
                required=["entity", "ability", "dc"],
            ),
        ),
        types.FunctionDeclaration(
            name="spawn_creature",
            description="Spawn a Humblewood bestiary monster or NPC onto the live battlemap using its official stat block.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "creature_name": types.Schema(type=types.Type.STRING, description="Official creature or NPC name"),
                    "display_name": types.Schema(type=types.Type.STRING, description="Optional unique display name"),
                    "x": types.Schema(type=types.Type.INTEGER, description="Grid X coordinate"),
                    "y": types.Schema(type=types.Type.INTEGER, description="Grid Y coordinate"),
                },
                required=["creature_name"],
            ),
        ),
        types.FunctionDeclaration(
            name="resolve_attack",
            description="Execute a deterministic 5e weapon attack between two live entities via the engine.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "attacker": types.Schema(type=types.Type.STRING, description="Attacker name or UUID"),
                    "target": types.Schema(type=types.Type.STRING, description="Target name or UUID"),
                    "weapon_slot": types.Schema(type=types.Type.STRING, description="MAIN_HAND or OFF_HAND"),
                },
                required=["attacker", "target"],
            ),
        ),
        types.FunctionDeclaration(
            name="adjust_entity_hp",
            description="Apply damage or healing directly to a live entity (e.g., spell damage, traps, healing potions).",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "entity": types.Schema(type=types.Type.STRING, description="Entity name or UUID"),
                    "amount": types.Schema(type=types.Type.INTEGER, description="HP amount"),
                    "mode": types.Schema(type=types.Type.STRING, description="damage or heal"),
                    "damage_type": types.Schema(type=types.Type.STRING, description="e.g., fire, slashing, piercing, bludgeoning"),
                },
                required=["entity", "amount", "mode"],
            ),
        ),
        types.FunctionDeclaration(
            name="update_companion",
            description="Record a memorable event in a party companion's memory and/or shift their attitude toward the party (-5..+5).",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "companion": types.Schema(type=types.Type.STRING, description="Companion name or id"),
                    "note": types.Schema(type=types.Type.STRING, description="Short memory (under 200 chars)"),
                    "attitude_delta": types.Schema(type=types.Type.INTEGER, description="Change in attitude, e.g. -1 or +2"),
                },
                required=["companion"],
            ),
        ),
        types.FunctionDeclaration(
            name="set_scene_visual",
            description="Display a Humblewood region map, battlemap, or animated spell GIF in the player UI.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "asset_type": types.Schema(type=types.Type.STRING, description="map, battlemap, gif, or standee"),
                    "asset_name": types.Schema(
                        type=types.Type.STRING,
                        description="Name/ID (e.g., World, Alderheart, The Avium, Winnowing Reach, Bandit Camp, Elizas Emporium, Inner Keep, Mokkden Caverns, Scorched Grove, Secret Laboratory, Susans Hut, Veil of Dusk)",
                    ),
                },
                required=["asset_type", "asset_name"],
            ),
        ),
    ]


def _make_function_response_part(
    name: str, response_payload: Dict[str, Any], call_id: Optional[str] = None
) -> types.Part:
    sig = inspect.signature(types.Part.from_function_response)
    kwargs: Dict[str, Any] = {"name": name, "response": {"result": response_payload}}
    if call_id is not None and "id" in sig.parameters:
        kwargs["id"] = call_id
    return types.Part.from_function_response(**kwargs)


def _extract_reply_text(response: Any) -> str:
    candidates = getattr(response, "candidates", None) or []
    if candidates:
        content = getattr(candidates[0], "content", None)
        parts = getattr(content, "parts", None) or []
        texts = [
            p.text
            for p in parts
            if getattr(p, "text", None) and not getattr(p, "thought", False)
        ]
        if texts:
            return "\n".join(texts).strip()
    fallback = getattr(response, "text", None)
    return (fallback or "").strip()


def _extract_function_calls(response: Any) -> List[Any]:
    direct = getattr(response, "function_calls", None)
    if direct:
        return list(direct)
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return []
    parts = getattr(getattr(candidates[0], "content", None), "parts", None) or []
    return [p.function_call for p in parts if getattr(p, "function_call", None)]


def _to_thinking_level_enum(level: str) -> Any:
    mapping = {
        "minimal": types.ThinkingLevel.MINIMAL,
        "low": types.ThinkingLevel.LOW,
        "medium": types.ThinkingLevel.MEDIUM,
        "high": types.ThinkingLevel.HIGH,
    }
    return mapping.get((level or "low").lower().strip(), types.ThinkingLevel.LOW)


class GeminiDM:
    """Orchestrates multi-turn Humblewood narration & tool execution via Gemini."""

    def __init__(
        self,
        knowledge: HumblewoodKnowledge,
        config: Optional[DMConfig] = None,
        client_factory: Optional[Callable[[str], Any]] = None,
    ) -> None:
        self.knowledge = knowledge
        self.config = config or DMConfig()
        self.client_factory = client_factory or (lambda key: genai.Client(api_key=key))
        self.tools = [types.Tool(function_declarations=_build_tool_declarations())]

    def _build_generate_config(self, session: CampaignSession) -> types.GenerateContentConfig:
        thinking_level = self.config.normalize_thinking_level(
            session.model, session.thinking_level
        )
        kwargs: Dict[str, Any] = {
            "system_instruction": (
                SYSTEM_INSTRUCTION
                + companions.prompt_block(session)
                + companions.balance_prompt_block(session, self.knowledge)
            ),
            "tools": self.tools,
            "max_output_tokens": self.config.max_output_tokens,
            "temperature": 0.7,
        }
        if "thinking_config" in types.GenerateContentConfig.model_fields:
            kwargs["thinking_config"] = types.ThinkingConfig(
                thinking_level=_to_thinking_level_enum(thinking_level),
                include_thoughts=False,
            )
        if "automatic_function_calling" in types.GenerateContentConfig.model_fields:
            kwargs["automatic_function_calling"] = types.AutomaticFunctionCallingConfig(
                disable=True
            )
        return types.GenerateContentConfig(**kwargs)

    def _execute_tool(
        self, name: str, args: Dict[str, Any], session: CampaignSession
    ) -> Dict[str, Any]:
        try:
            if name == "lookup_humblewood_lore":
                hits = self.knowledge.search_lore(
                    query=str(args.get("query", "")),
                    category=args.get("category"),
                    include_adventure=False,
                    limit=4,
                )
                return {"hits": hits}

            if name == "lookup_adventure_module":
                part_num = args.get("part_number")
                part_int = int(part_num) if part_num is not None else session.adventure_part
                hits = self.knowledge.lookup_adventure(
                    part_number=part_int,
                    query=args.get("query"),
                    limit=3,
                )
                return {"dm_only_notes": hits}

            if name == "lookup_creature_statblock":
                creature = self.knowledge.get_creature(str(args.get("name", "")))
                if not creature:
                    return {"error": f"Creature '{args.get('name')}' not found."}
                trimmed = {k: v for k, v in creature.items() if k != "raw_text"}
                trimmed["traits_and_actions"] = creature.get("raw_text", "")[:1800]
                return trimmed

            if name == "get_game_state":
                return {
                    "location": session.current_location,
                    "adventure_part": session.adventure_part,
                    "active_scene": session.active_scene,
                    "party_balance": companions.party_balance(session, self.knowledge),
                    "entities": engine_bridge.get_battlefield_state(),
                }

            if name == "roll_dice":
                return engine_bridge.roll_dice_expression(
                    expression=str(args.get("expression", "1d20")),
                    reason=str(args.get("reason", "")),
                    advantage=str(args.get("advantage", "normal")),
                )

            if name == "perform_skill_check":
                return engine_bridge.perform_skill_check(
                    entity_ref=str(args.get("entity", "")),
                    skill=str(args.get("skill", "")),
                    dc=int(args.get("dc", 10)),
                )

            if name == "perform_saving_throw":
                return engine_bridge.perform_saving_throw(
                    entity_ref=str(args.get("entity", "")),
                    ability=str(args.get("ability", "")),
                    dc=int(args.get("dc", 10)),
                )

            if name == "spawn_creature":
                x = int(args.get("x", 16))
                y = int(args.get("y", 10))
                return engine_bridge.spawn_humblewood_creature(
                    knowledge=self.knowledge,
                    creature_name=str(args.get("creature_name", "")),
                    display_name=args.get("display_name"),
                    position=(x, y),
                )

            if name == "resolve_attack":
                return engine_bridge.resolve_attack(
                    attacker_ref=str(args.get("attacker", "")),
                    target_ref=str(args.get("target", "")),
                    weapon_slot=str(args.get("weapon_slot", "MAIN_HAND")),
                )

            if name == "adjust_entity_hp":
                return engine_bridge.adjust_entity_hp(
                    entity_ref=str(args.get("entity", "")),
                    amount=int(args.get("amount", 0)),
                    mode=str(args.get("mode", "damage")),
                    damage_type=str(args.get("damage_type", "bludgeoning")),
                )

            if name == "update_companion":
                return companions.update_memory(
                    session,
                    str(args.get("companion", "")),
                    note=str(args.get("note", "")),
                    attitude_delta=int(args.get("attitude_delta", 0) or 0),
                )

            if name == "set_scene_visual":
                asset = self.knowledge.resolve_visual_asset(
                    str(args.get("asset_type", "")),
                    str(args.get("asset_name", "")),
                )
                if not asset:
                    return {
                        "error": f"Visual asset not found for {args.get('asset_type')}: {args.get('asset_name')}"
                    }
                if asset["type"] == "gif":
                    session.active_spell_gif = asset
                else:
                    session.active_scene = asset
                    if asset["type"] in ("map", "battlemap"):
                        session.current_location = asset["name"]
                return {"displayed": asset}

            return {"error": f"Unknown tool '{name}'"}
        except Exception as exc:
            return {"error": str(exc)}

    def chat(
        self,
        session: CampaignSession,
        user_message: str,
        api_key_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        api_key = self.config.resolve_api_key(api_key_override)
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in .env or enter it in the DM panel."
            )

        client = self.client_factory(api_key)
        session.add_message("user", user_message)

        # The journal is only shown at the start of a session and then every N player turns
        # (saves tokens); in between, the DM relies on the recent chat window.
        model_text = user_message
        if journal.should_inject(session, self.config.journal_read_every_turns):
            model_text = journal.prompt_block(session).strip() + "\n\nPLAYER ACTION: " + user_message
            session.journal_last_injected = journal.user_turn_count(session)

        # Append current user message
        user_content = types.Content(
            role="user",
            parts=[types.Part.from_text(text=model_text)],
        )
        session.gemini_contents.append(user_content)
        session.trim_history(self.config.max_history_messages)

        gen_config = self._build_generate_config(session)
        tool_events: List[Dict[str, Any]] = []
        reply_text = ""

        for _ in range(self.config.max_tool_rounds):
            response = client.models.generate_content(
                model=session.model,
                contents=session.gemini_contents,
                config=gen_config,
            )

            usage_meta = getattr(response, "usage_metadata", None)
            if usage_meta is not None:
                session.record_usage(
                    prompt_tokens=getattr(usage_meta, "prompt_token_count", 0) or 0,
                    output_tokens=getattr(usage_meta, "candidates_token_count", 0) or 0,
                    total_tokens=getattr(usage_meta, "total_token_count", 0) or 0,
                )

            candidates = getattr(response, "candidates", None) or []
            if not candidates:
                reply_text = "The DM pauses silently (no response candidate returned)."
                break

            model_content = candidates[0].content
            function_calls = _extract_function_calls(response)

            # CRITICAL: Append candidates[0].content unmodified to preserve thought_signature
            # across tool-calling turns on Gemini 3+/4 models.
            session.gemini_contents.append(model_content)

            if not function_calls:
                reply_text = _extract_reply_text(response) or "(No narration returned.)"
                break

            response_parts: List[types.Part] = []
            for fc in function_calls:
                fc_name = fc.name
                fc_args = dict(fc.args or {})
                fc_id = getattr(fc, "id", None)
                result = self._execute_tool(fc_name, fc_args, session)
                tool_events.append(
                    {"tool": fc_name, "args": fc_args, "result": result}
                )
                response_parts.append(
                    _make_function_response_part(fc_name, result, call_id=fc_id)
                )

            session.gemini_contents.append(
                types.Content(role="user", parts=response_parts)
            )
        else:
            reply_text = (
                reply_text
                or "I finished resolving several game steps—what would you like to do next?"
            )

        session.usage["turns"] += 1
        session.add_message("assistant", reply_text, tool_events=tool_events)
        session.trim_history(self.config.max_history_messages)

        # Roll new events into the campaign journal (cheap model; never breaks the chat).
        if journal.needs_update(session, self.config.journal_every_turns):
            try:
                journal.update_journal(client, session, self.config.journal_model)
            except Exception:
                pass

        return {
            "reply": reply_text,
            "tool_events": tool_events,
            "active_scene": dict(session.active_scene),
            "active_spell_gif": dict(session.active_spell_gif) if session.active_spell_gif else None,
            "entities": engine_bridge.get_battlefield_state(),
            "usage": dict(session.usage),
            "model": session.model,
        }
