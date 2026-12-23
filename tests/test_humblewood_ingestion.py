"""Tests validating cleaned Humblewood PDF ingestion and visual asset links."""

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data" / "humblewood"
UI_PUBLIC = REPO_ROOT / "ui" / "public"


def _load(name: str):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def test_bestiary_and_npcs_complete_and_clean():
    bestiary = _load("bestiary.json")
    npcs = _load("npcs.json")
    assert len(bestiary) == 13
    assert len(npcs) == 33

    required = ("name", "slug", "armor_class", "ac_value", "hit_points", "hp_average", "speed", "challenge", "cr_value", "abilities", "raw_text")
    for row in bestiary + npcs:
        for key in required:
            assert key in row and row[key] is not None, f"Missing {key} in {row.get('name')}"
        assert set(row["abilities"].keys()) == {"STR", "DEX", "CON", "INT", "WIS", "CHA"}
        assert "\x03" not in row["raw_text"]
        assert "\xad" not in row["raw_text"]

    # Ensure previously collided entries are distinct
    by_name = {r["name"]: r for r in bestiary}
    assert by_name["Birdfolk Skeleton"]["hp_average"] != by_name["Aspect of Fire"]["hp_average"]
    assert by_name["Swarm of Emberbats"]["ac_value"] != by_name["Emberbat"]["ac_value"] or (
        by_name["Swarm of Emberbats"]["hp_average"] != by_name["Emberbat"]["hp_average"]
    )
    npc_names = {r["name"] for r in npcs}
    assert "Cervan Bandit General" in npc_names
    assert "Birdfolk Skirmisher" in npc_names
    assert "Birdfolk Sailor" in npc_names
    assert "Vulpin Noble" in npc_names


def test_locations_unique_and_clean():
    locations = _load("locations.json")
    assert len(locations) == 12
    texts = [l["text"] for l in locations]
    assert len(set(texts)) == 12
    for loc in locations:
        assert len(loc["text"]) > 100
        assert "\x03" not in loc["text"]
        assert "\xad" not in loc["text"]


def test_spells_linked_to_existing_gifs():
    spells = _load("spells.json")
    assert len(spells) == 10
    for sp in spells:
        assert sp.get("level_school")
        assert sp.get("gif"), f"Missing gif for {sp['name']}"
        gif_path = UI_PUBLIC / sp["gif"].lstrip("/")
        assert gif_path.exists(), f"GIF file missing: {gif_path}"
        assert "\x03" not in sp["description"]
        assert "\xad" not in sp["description"]


def test_magic_items_and_manifest_clean():
    items = _load("magic_items.json")
    assert len(items) == 7
    for item in items:
        assert item["type_rarity"]
        assert len(item["description"]) > 40
        assert "\x03" not in item["description"]
        assert "\xad" not in item["description"]

    manifest = json.loads((UI_PUBLIC / "humblewood" / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["maps"]) == 4
    assert len(manifest["battlemaps"]) == 7
    assert len(manifest["gifs"]) == 10
    assert len(manifest["standees"]) == 16
    map_names = {m["name"] for m in manifest["maps"]}
    assert "The Avium" in map_names
    assert "Winnowing Reach" in map_names
