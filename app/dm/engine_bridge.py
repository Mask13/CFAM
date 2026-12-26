"""Bridge between deterministic D&D 5e engine mechanics and Gemini DM tools."""

from __future__ import annotations

import random
import re
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID, uuid4

from dnd.actions import Attack, AttackEvent
from dnd.blocks.abilities import AbilityConfig, AbilityScoresConfig
from dnd.blocks.action_economy import ActionEconomyConfig
from dnd.blocks.equipment import (
    ArmorType,
    BodyArmor,
    BodyPart,
    EquipmentConfig,
    Range,
    Weapon,
    WeaponProperty,
    WeaponSlot,
)
from dnd.blocks.health import HealthConfig, HitDiceConfig
from dnd.blocks.saving_throws import SavingThrowSetConfig
from dnd.blocks.skills import SkillSetConfig
from dnd.core.base_tiles import Tile, floor_factory
from dnd.core.events import AbilityName, RangeType, SkillName
from dnd.core.modifiers import DamageType
from dnd.core.values import ModifiableValue
from dnd.entity import Entity, EntityConfig
from app.dm.knowledge import HumblewoodKnowledge

VALID_SKILLS = {
    "acrobatics", "animal_handling", "arcana", "athletics",
    "deception", "history", "insight", "intimidation",
    "investigation", "medicine", "nature", "perception",
    "performance", "persuasion", "religion", "sleight_of_hand",
    "stealth", "survival",
}

VALID_ABILITIES = {
    "strength", "dexterity", "constitution",
    "intelligence", "wisdom", "charisma",
}

AVAILABLE_SPRITES = [
    "death_knight.png",
    "deep_elf_fighter_new.png",
    "hell_knight_new.png",
]

VALID_DAMAGE_DICE = {4, 6, 8, 10, 12, 20}

CLASS_PRESETS: Dict[str, Dict[str, Any]] = {
    "fighter": {"hd": 10, "ac": 16, "weapon": ("Longsword", 1, 8, DamageType.SLASHING), "abilities": {"STR": 15, "DEX": 12, "CON": 14, "INT": 10, "WIS": 12, "CHA": 10}},
    "rogue": {"hd": 8, "ac": 14, "weapon": ("Rapier", 1, 8, DamageType.PIERCING), "abilities": {"STR": 10, "DEX": 16, "CON": 12, "INT": 13, "WIS": 12, "CHA": 13}},
    "ranger": {"hd": 10, "ac": 14, "weapon": ("Shortsword", 1, 6, DamageType.PIERCING), "abilities": {"STR": 12, "DEX": 15, "CON": 14, "INT": 10, "WIS": 14, "CHA": 10}},
    "cleric": {"hd": 8, "ac": 16, "weapon": ("Mace", 1, 6, DamageType.BLUDGEONING), "abilities": {"STR": 12, "DEX": 10, "CON": 14, "INT": 10, "WIS": 16, "CHA": 12}},
    "bard": {"hd": 8, "ac": 13, "weapon": ("Rapier", 1, 8, DamageType.PIERCING), "abilities": {"STR": 9, "DEX": 14, "CON": 12, "INT": 12, "WIS": 12, "CHA": 16}},
    "wizard": {"hd": 6, "ac": 12, "weapon": ("Quarterstaff", 1, 6, DamageType.BLUDGEONING), "abilities": {"STR": 8, "DEX": 14, "CON": 12, "INT": 16, "WIS": 13, "CHA": 10}},
    "barbarian": {"hd": 12, "ac": 14, "weapon": ("Greataxe", 1, 12, DamageType.SLASHING), "abilities": {"STR": 16, "DEX": 13, "CON": 15, "INT": 9, "WIS": 11, "CHA": 10}},
    "druid": {"hd": 8, "ac": 13, "weapon": ("Scimitar", 1, 6, DamageType.SLASHING), "abilities": {"STR": 10, "DEX": 13, "CON": 13, "INT": 12, "WIS": 16, "CHA": 11}},
}

DAMAGE_TYPE_MAP: Dict[str, DamageType] = {dt.value.lower(): dt for dt in DamageType}


def _parse_damage_type(value: str) -> DamageType:
    key = (value or "bludgeoning").strip().lower()
    if key in DAMAGE_TYPE_MAP:
        return DAMAGE_TYPE_MAP[key]
    for k, dt in DAMAGE_TYPE_MAP.items():
        if k in key:
            return dt
    return DamageType.BLUDGEONING


def _cr_to_proficiency(cr_value: Optional[float]) -> int:
    if cr_value is None or cr_value < 5:
        return 2
    return max(2, int((cr_value - 1) // 4) + 2)


def _ability_mod(score: int) -> int:
    return (score - 10) // 2


def _ensure_floor_tile(position: Tuple[int, int]) -> None:
    if Tile.get_tile_at_position(position) is None:
        floor_factory(position)


def find_entity(identifier: str) -> Optional[Entity]:
    if not identifier:
        return None
    raw = identifier.strip()
    try:
        entity = Entity.get(UUID(raw))
        if entity is not None:
            return entity
    except ValueError:
        pass
    low = raw.lower()
    entities = Entity.get_all_entities()
    for ent in entities:
        if ent.name.lower() == low:
            return ent
    for ent in entities:
        if low in ent.name.lower() or ent.name.lower() in low:
            return ent
    return None


def remove_entity(uuid_str: str) -> bool:
    """Remove a single entity from the engine registries (e.g., a dismissed companion)."""
    ent = find_entity(uuid_str) if uuid_str else None
    if not ent:
        return False
    ENTITY_SOURCES.pop(str(ent.uuid), None)
    Entity._entity_registry.pop(ent.uuid, None)
    at_pos = Entity._entity_by_position.get(ent.position, [])
    if ent in at_pos:
        at_pos.remove(ent)
    return True


# uuid -> recipe used to rebuild the entity when loading a saved campaign
ENTITY_SOURCES: Dict[str, Dict[str, Any]] = {}


def export_entities() -> List[Dict[str, Any]]:
    """Serialize every entity we know how to rebuild (recipe + position + damage)."""
    rows: List[Dict[str, Any]] = []
    for ent in Entity.get_all_entities():
        recipe = ENTITY_SOURCES.get(str(ent.uuid))
        if not recipe:
            continue
        rows.append(
            {
                "old_uuid": str(ent.uuid),
                "recipe": recipe,
                "position": list(ent.position),
                "damage_taken": int(ent.health.damage_taken),
            }
        )
    return rows


def restore_entities(knowledge: HumblewoodKnowledge, rows: List[Dict[str, Any]]) -> Dict[str, str]:
    """Rebuild saved entities from scratch; returns {old_uuid: new_uuid}."""
    clear_all_entities()
    mapping: Dict[str, str] = {}
    for row in rows:
        r = row["recipe"]
        pos = tuple(row["position"])
        if r["kind"] == "hero":
            info = create_humblewood_hero(
                knowledge, r["name"], race=r["race"], role_class=r["class"],
                level=r["level"], position=pos,
            )
        else:
            info = spawn_humblewood_creature(
                knowledge, r["statblock"], display_name=r["name"], position=pos,
                sprite_name=r.get("sprite"),
            )
        ent = find_entity(info["uuid"])
        if ent is not None:
            ent.health.damage_taken = int(row.get("damage_taken", 0))
        mapping[row["old_uuid"]] = info["uuid"]
    return mapping


def clear_all_entities() -> None:
    ENTITY_SOURCES.clear()
    Entity._entity_registry.clear()
    Entity._entity_by_position.clear()


def roll_dice_expression(
    expression: str, reason: str = "", advantage: str = "normal"
) -> Dict[str, Any]:
    expr = expression.strip().lower().replace(" ", "")
    m = re.fullmatch(r"(\d*)d(\d+)([+-]\d+)?", expr)
    if not m:
        raise ValueError(
            f"Invalid dice expression '{expression}'. Use format like '1d20+4', '2d6', or 'd20-1'."
        )
    count = int(m.group(1)) if m.group(1) else 1
    sides = int(m.group(2))
    modifier = int(m.group(3)) if m.group(3) else 0
    if count < 1 or count > 50 or sides < 2 or sides > 1000:
        raise ValueError("Dice count must be 1..50 and sides 2..1000.")

    adv = (advantage or "normal").lower().strip()
    if count == 1 and sides == 20 and adv in ("advantage", "disadvantage"):
        rolls = [random.randint(1, 20), random.randint(1, 20)]
        kept = max(rolls) if adv == "advantage" else min(rolls)
        total = kept + modifier
    else:
        adv = "normal"
        rolls = [random.randint(1, sides) for _ in range(count)]
        kept = sum(rolls)
        total = kept + modifier

    return {
        "expression": expression,
        "rolls": rolls,
        "kept": kept,
        "modifier": modifier,
        "total": total,
        "advantage": adv,
        "reason": reason,
    }


def _parse_first_attack(raw_text: str, source_id: UUID) -> Weapon:
    # Example: "Bite. Melee Weapon Attack: +5 to hit, reach 5 ft., one target. Hit: 8 (1d10 + 3) piercing damage."
    atk_pat = re.search(
        r"([A-Za-z][A-Za-z \-']+?)\.\s+(Melee|Ranged)[^.\n]*?\+(\d+)\s+to hit,\s*"
        r"(?:reach|range)\s+(\d+)(?:/(\d+))?\s*ft\.[^.\n]*?Hit:\s*\d+\s*\((\d+)d(\d+)(?:\s*([+-])\s*(\d+))?\)\s*([a-z]+)\s+damage",
        raw_text,
        re.I | re.S,
    )
    if atk_pat:
        atk_name = atk_pat.group(1).strip().splitlines()[-1].strip()
        mode = atk_pat.group(2).lower()
        reach = int(atk_pat.group(4))
        long_range = int(atk_pat.group(5)) if atk_pat.group(5) else None
        dice_num = int(atk_pat.group(6))
        dice_val = int(atk_pat.group(7))
        if dice_val not in VALID_DAMAGE_DICE:
            dice_val = 6
        dmg_type = _parse_damage_type(atk_pat.group(10))
        rng = (
            Range(type=RangeType.RANGE, normal=reach, long=long_range)
            if mode == "ranged"
            else Range(type=RangeType.REACH, normal=max(5, reach))
        )
        props = [WeaponProperty.RANGED] if mode == "ranged" else []
        return Weapon(
            source_entity_uuid=source_id,
            name=atk_name[:40],
            description=f"Parsed from Humblewood stat block: {atk_name}",
            damage_dice=dice_val,  # type: ignore[arg-type]
            dice_numbers=max(1, dice_num),
            damage_type=dmg_type,
            properties=props,
            range=rng,
            attack_bonus=ModifiableValue.create(
                source_entity_uuid=source_id, base_value=0, value_name="Attack Bonus"
            ),
        )
    return Weapon(
        source_entity_uuid=source_id,
        name="Natural Strike",
        description="Fallback melee attack",
        damage_dice=6,
        dice_numbers=1,
        damage_type=DamageType.BLUDGEONING,
        properties=[],
        range=Range(type=RangeType.REACH, normal=5),
        attack_bonus=ModifiableValue.create(
            source_entity_uuid=source_id, base_value=0, value_name="Attack Bonus"
        ),
    )


def _pick_sprite(name: str, category: str) -> str:
    low = name.lower()
    if any(k in low for k in ("fire", "ember", "ash", "demon", "skeleton", "cobble")):
        return "hell_knight_new.png"
    if category == "npc":
        return "deep_elf_fighter_new.png"
    return "death_knight.png"


def _build_entity_from_stats(
    *,
    name: str,
    description: str,
    abilities: Dict[str, int],
    ac_value: int,
    target_hp: int,
    proficiency_bonus: int,
    position: Tuple[int, int],
    sprite_name: str,
    weapon: Weapon,
) -> Entity:
    entity_uuid = uuid4()
    con_mod = _ability_mod(abilities.get("CON", 10))
    # Use a single d8 average HitDice (5 + CON mod) and bridge the delta via max_hit_points_bonus.
    # This avoids HitDiceConfig rejecting d20 hit dice (e.g., Aspect of Fire 12d20 + 48).
    base_hp_from_hd = 5 + con_mod
    hp_bonus = max(1, target_hp) - base_hp_from_hd

    ability_cfg = AbilityScoresConfig(
        strength=AbilityConfig(ability_score=abilities.get("STR", 10)),
        dexterity=AbilityConfig(ability_score=abilities.get("DEX", 10)),
        constitution=AbilityConfig(ability_score=abilities.get("CON", 10)),
        intelligence=AbilityConfig(ability_score=abilities.get("INT", 10)),
        wisdom=AbilityConfig(ability_score=abilities.get("WIS", 10)),
        charisma=AbilityConfig(ability_score=abilities.get("CHA", 10)),
    )
    health_cfg = HealthConfig(
        hit_dices=[
            HitDiceConfig(
                hit_dice_value=8,
                hit_dice_count=1,
                mode="average",
                ignore_first_level=True,
            )
        ],
        max_hit_points_bonus=hp_bonus,
    )
    entity_cfg = EntityConfig(
        ability_scores=ability_cfg,
        skill_set=SkillSetConfig(),
        saving_throws=SavingThrowSetConfig(),
        health=health_cfg,
        equipment=EquipmentConfig(),
        action_economy=ActionEconomyConfig(),
        proficiency_bonus=proficiency_bonus,
        position=position,
        sprite_name=sprite_name,
    )
    _ensure_floor_tile(position)
    entity = Entity.create(
        source_entity_uuid=entity_uuid,
        name=name,
        description=description,
        config=entity_cfg,
    )

    # Set exact AC using heavy armor with max_dex_bonus=0
    armor = BodyArmor(
        source_entity_uuid=entity.uuid,
        name=f"{name} Defense",
        description="Stat-block armor class",
        type=ArmorType.HEAVY,
        body_part=BodyPart.BODY,
        ac=ModifiableValue.create(
            source_entity_uuid=entity.uuid,
            base_value=ac_value,
            value_name="Armor Class",
        ),
        max_dex_bonus=ModifiableValue.create(
            source_entity_uuid=entity.uuid,
            base_value=0,
            value_name="Max Dex Bonus",
        ),
    )
    weapon.source_entity_uuid = entity.uuid
    weapon.attack_bonus.source_entity_uuid = entity.uuid
    entity.equipment.equip(armor)
    entity.equipment.equip(weapon, WeaponSlot.MAIN_HAND)
    Entity.update_all_entities_senses()
    return entity


def spawn_humblewood_creature(
    knowledge: HumblewoodKnowledge,
    creature_name: str,
    display_name: Optional[str] = None,
    position: Tuple[int, int] = (16, 10),
    sprite_name: Optional[str] = None,
) -> Dict[str, Any]:
    creature = knowledge.get_creature(creature_name)
    if not creature:
        raise ValueError(f"Unknown Humblewood creature or NPC: '{creature_name}'")

    raw_abilities = creature.get("abilities", {})
    abilities = {
        k: int(raw_abilities.get(k, {}).get("score", 10))
        for k in ("STR", "DEX", "CON", "INT", "WIS", "CHA")
    }
    ac_value = int(creature.get("ac_value") or 10)
    target_hp = int(creature.get("hp_average") or 10)
    prof = _cr_to_proficiency(creature.get("cr_value"))
    chosen_sprite = (
        sprite_name
        if sprite_name in AVAILABLE_SPRITES
        else _pick_sprite(creature["name"], creature.get("category", "bestiary"))
    )
    final_name = (display_name or creature["name"]).strip()
    temp_id = uuid4()
    weapon = _parse_first_attack(creature.get("raw_text", ""), temp_id)
    description = (
        f"{creature.get('size_type_alignment', 'Humblewood creature')} | "
        f"CR {creature.get('challenge', '?')} | Speed {creature.get('speed', '30 ft.')}"
    )

    entity = _build_entity_from_stats(
        name=final_name,
        description=description,
        abilities=abilities,
        ac_value=ac_value,
        target_hp=target_hp,
        proficiency_bonus=prof,
        position=position,
        sprite_name=chosen_sprite,
        weapon=weapon,
    )
    ENTITY_SOURCES[str(entity.uuid)] = {
        "kind": "creature",
        "statblock": creature["name"],
        "name": final_name,
        "sprite": chosen_sprite,
    }
    return {
        "uuid": str(entity.uuid),
        "name": entity.name,
        "source_statblock": creature["name"],
        "category": creature.get("category"),
        "hp": entity.get_hp(),
        "max_hp": _get_max_hp(entity),
        "ac": entity.ac_bonus().normalized_score,
        "cr": creature.get("challenge"),
        "position": list(entity.position),
        "sprite_name": entity.sprite_name,
        "weapon": weapon.name,
    }


def create_humblewood_hero(
    knowledge: HumblewoodKnowledge,
    name: str,
    race: str = "Corvum",
    role_class: str = "Fighter",
    level: int = 1,
    abilities: Optional[Dict[str, int]] = None,
    position: Tuple[int, int] = (15, 10),
) -> Dict[str, Any]:
    preset = CLASS_PRESETS.get(role_class.lower().strip(), CLASS_PRESETS["fighter"])
    final_abilities = dict(preset["abilities"])
    if abilities:
        for k, v in abilities.items():
            key = k.upper()[:3]
            if key in final_abilities:
                final_abilities[key] = int(v)

    con_mod = _ability_mod(final_abilities["CON"])
    hd = preset["hd"]
    level = max(1, min(20, int(level)))
    target_hp = hd + con_mod + (level - 1) * ((hd // 2) + 1 + con_mod)
    target_hp = max(1, target_hp)
    prof = 2 + (level - 1) // 4

    w_name, w_count, w_dice, w_type = preset["weapon"]
    weapon = Weapon(
        source_entity_uuid=uuid4(),
        name=w_name,
        description=f"Starter {role_class} weapon",
        damage_dice=w_dice,
        dice_numbers=w_count,
        damage_type=w_type,
        properties=[WeaponProperty.FINESSE] if w_name in ("Rapier", "Scimitar", "Shortsword") else [],
        range=Range(type=RangeType.REACH, normal=5),
        attack_bonus=ModifiableValue.create(
            source_entity_uuid=uuid4(), base_value=0, value_name="Attack Bonus"
        ),
    )

    race_entry = knowledge.get_race(race)
    race_title = race_entry["title"] if race_entry else race
    description = f"Level {level} {race_title} {role_class.title()} adventurer in Humblewood."

    entity = _build_entity_from_stats(
        name=name.strip() or "Wanderer",
        description=description,
        abilities=final_abilities,
        ac_value=preset["ac"],
        target_hp=target_hp,
        proficiency_bonus=prof,
        position=position,
        sprite_name="deep_elf_fighter_new.png",
        weapon=weapon,
    )
    ENTITY_SOURCES[str(entity.uuid)] = {
        "kind": "hero",
        "name": entity.name,
        "race": race,
        "class": role_class,
        "level": level,
    }
    return {
        "uuid": str(entity.uuid),
        "name": entity.name,
        "race": race_title,
        "class": role_class.title(),
        "level": level,
        "hp": entity.get_hp(),
        "max_hp": _get_max_hp(entity),
        "ac": entity.ac_bonus().normalized_score,
        "position": list(entity.position),
        "weapon": weapon.name,
    }


def _get_max_hp(entity: Entity) -> int:
    con_mod = entity.ability_scores.get_ability("constitution").get_combined_values().normalized_score
    return (
        entity.health.get_max_hit_dices_points(con_mod)
        + entity.health.max_hit_points_bonus.score
    )


def perform_skill_check(entity_ref: str, skill: str, dc: int) -> Dict[str, Any]:
    from dnd.core.dice import AttackOutcome, RollType
    from dnd.entity import determine_attack_outcome

    entity = find_entity(entity_ref)
    if not entity:
        raise ValueError(f"Entity not found: '{entity_ref}'")
    skill_key = skill.strip().lower().replace(" ", "_")
    if skill_key not in VALID_SKILLS:
        raise ValueError(f"Invalid skill '{skill}'. Valid skills: {sorted(VALID_SKILLS)}")

    prev_target = entity.target_entity_uuid
    if prev_target is not None:
        entity.clear_target_entity()
    try:
        bonus_val = entity.skill_bonus(None, skill_key)  # type: ignore[arg-type]
        roll = entity.roll_d20(bonus_val, RollType.CHECK)
        outcome = determine_attack_outcome(roll, int(dc))
    finally:
        if prev_target is not None:
            entity.set_target_entity(prev_target)
    success = outcome not in (AttackOutcome.MISS, AttackOutcome.CRIT_MISS)
    return {
        "entity": entity.name,
        "entity_uuid": str(entity.uuid),
        "skill": skill_key,
        "dc": int(dc),
        "natural_roll": roll.results,
        "bonus": roll.bonus,
        "total": roll.total,
        "outcome": outcome.value,
        "success": bool(success),
    }


def perform_saving_throw(entity_ref: str, ability: str, dc: int) -> Dict[str, Any]:
    from dnd.core.dice import AttackOutcome, RollType
    from dnd.entity import determine_attack_outcome

    entity = find_entity(entity_ref)
    if not entity:
        raise ValueError(f"Entity not found: '{entity_ref}'")
    ab_key = ability.strip().lower()
    if ab_key not in VALID_ABILITIES:
        raise ValueError(f"Invalid ability '{ability}'. Valid: {sorted(VALID_ABILITIES)}")

    prev_target = entity.target_entity_uuid
    if prev_target is not None:
        entity.clear_target_entity()
    try:
        bonus_val = entity.saving_throw_bonus(None, ab_key)  # type: ignore[arg-type]
        roll = entity.roll_d20(bonus_val, RollType.SAVE)
        outcome = determine_attack_outcome(roll, int(dc))
    finally:
        if prev_target is not None:
            entity.set_target_entity(prev_target)
    success = outcome not in (AttackOutcome.MISS, AttackOutcome.CRIT_MISS)
    return {
        "entity": entity.name,
        "entity_uuid": str(entity.uuid),
        "ability": ab_key,
        "dc": int(dc),
        "natural_roll": roll.results,
        "bonus": roll.bonus,
        "total": roll.total,
        "outcome": outcome.value,
        "success": bool(success),
    }


def resolve_attack(
    attacker_ref: str,
    target_ref: str,
    weapon_slot: str = "MAIN_HAND",
    refresh_action: bool = True,
) -> Dict[str, Any]:
    attacker = find_entity(attacker_ref)
    target = find_entity(target_ref)
    if not attacker:
        raise ValueError(f"Attacker not found: '{attacker_ref}'")
    if not target:
        raise ValueError(f"Target not found: '{target_ref}'")

    slot_val = (weapon_slot or "MAIN_HAND").upper().strip()
    slot = WeaponSlot.OFF_HAND if slot_val == "OFF_HAND" else WeaponSlot.MAIN_HAND

    if refresh_action and not attacker.action_economy.can_afford("actions", 1):
        attacker.action_economy.reset_all_costs()

    Entity.update_all_entities_senses()
    # Ensure target is visible in senses when attacker is adjacent/nearby
    attack = Attack(
        name=f"{attacker.name} attacks {target.name}",
        source_entity_uuid=attacker.uuid,
        target_entity_uuid=target.uuid,
        weapon_slot=slot,
    )
    event = attack.apply()
    if event is None or not isinstance(event, AttackEvent):
        return {"canceled": True, "reason": "Attack could not be executed."}
    if event.canceled:
        return {
            "canceled": True,
            "attacker": attacker.name,
            "target": target.name,
            "reason": event.status_message or "Attack canceled (out of range or line of sight).",
        }

    damage_total = sum(r.total for r in event.damage_rolls) if event.damage_rolls else 0
    return {
        "canceled": False,
        "attacker": attacker.name,
        "target": target.name,
        "weapon_slot": slot.value,
        "attack_roll": event.dice_roll.results if event.dice_roll else None,
        "attack_bonus": event.dice_roll.bonus if event.dice_roll else None,
        "attack_total": event.dice_roll.total if event.dice_roll else None,
        "target_ac": event.ac.normalized_score if event.ac else None,
        "outcome": event.attack_outcome.value if event.attack_outcome else None,
        "damage_total": damage_total,
        "damage_types": [d.damage_type.value for d in event.damages] if event.damages else [],
        "target_hp_remaining": target.get_hp(),
        "target_max_hp": _get_max_hp(target),
    }


def adjust_entity_hp(
    entity_ref: str,
    amount: int,
    mode: str = "damage",
    damage_type: str = "bludgeoning",
) -> Dict[str, Any]:
    entity = find_entity(entity_ref)
    if not entity:
        raise ValueError(f"Entity not found: '{entity_ref}'")
    amt = max(0, int(amount))
    mode_norm = (mode or "damage").lower().strip()
    if mode_norm == "heal":
        entity.health.heal(amt)
    else:
        dt = _parse_damage_type(damage_type)
        entity.health.take_damage(amt, dt, source_entity_uuid=entity.uuid)
    hp_now = entity.get_hp()
    return {
        "entity": entity.name,
        "entity_uuid": str(entity.uuid),
        "mode": mode_norm,
        "amount": amt,
        "hp": hp_now,
        "max_hp": _get_max_hp(entity),
        "damage_taken": entity.health.damage_taken,
        "defeated": hp_now <= 0,
    }


def get_battlefield_state() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for entity in Entity.get_all_entities():
        rows.append(
            {
                "uuid": str(entity.uuid),
                "name": entity.name,
                "description": entity.description,
                "hp": entity.get_hp(),
                "max_hp": _get_max_hp(entity),
                "ac": entity.ac_bonus().normalized_score,
                "position": list(entity.position),
                "conditions": list(entity.active_conditions.keys()),
                "sprite_name": entity.sprite_name,
            }
        )
    return rows
