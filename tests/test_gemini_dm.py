"""Tests for HumblewoodKnowledge, engine_bridge, GeminiDM tool loop, and FastAPI routes."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from google.genai import types

from app.api.routes import dm as dm_route
from app.dm import engine_bridge
from app.dm.config import DMConfig
from app.dm.gemini_dm import GeminiDM
from app.dm.knowledge import HumblewoodKnowledge
from app.dm.session import CampaignSession
from app.main import app


@pytest.fixture(autouse=True)
def clean_entities():
    engine_bridge.clear_all_entities()
    yield
    engine_bridge.clear_all_entities()


def test_knowledge_lookups():
    kb = HumblewoodKnowledge()
    ashsnake = kb.get_creature("Ashsnake")
    assert ashsnake is not None and ashsnake["ac_value"] == 14 and ashsnake["hp_average"] == 67

    alderheart = kb.get_location("Alderheart")
    assert alderheart is not None and "great tree" in alderheart["text"].lower() or "alderheart" in alderheart["text"].lower()

    veil = kb.get_spell("Veil of Dusk")
    assert veil is not None and veil["gif"] == "/humblewood/gifs/VeilofDusk.gif"

    adv = kb.lookup_adventure(part_number=1, query="Meadowfen", limit=2)
    assert len(adv) >= 1
    assert "Part 1" in adv[0]["part"]

    # Non-adventure lore search should exclude Adventure in the Wood
    hits = kb.search_lore("Scorched Grove", include_adventure=False, limit=5)
    assert any(h["title"] == "Scorched Grove" for h in hits)


def test_engine_bridge_spawn_aspect_of_fire_and_mechanics():
    kb = HumblewoodKnowledge()

    # Aspect of Fire uses 12d20+48 in PDF; verify HitDiceConfig guard works cleanly!
    aspect = engine_bridge.spawn_humblewood_creature(kb, "Aspect of Fire", position=(16, 10))
    assert aspect["hp"] == 174
    assert aspect["max_hp"] == 174
    assert aspect["ac"] == 15

    guard = engine_bridge.spawn_humblewood_creature(kb, "Birdfolk Guard", display_name="Guard A", position=(16, 11))
    assert guard["hp"] == 11
    assert guard["ac"] == 16

    hero = engine_bridge.create_humblewood_hero(kb, name="Pip", race="Corvum", role_class="Ranger", level=1, position=(15, 11))
    assert hero["name"] == "Pip"
    assert hero["race"] == "Corvum"
    assert hero["hp"] >= 10

    roll = engine_bridge.roll_dice_expression("2d6+3", reason="test damage")
    assert 5 <= roll["total"] <= 15
    assert len(roll["rolls"]) == 2

    adv_roll = engine_bridge.roll_dice_expression("1d20+2", advantage="advantage")
    assert len(adv_roll["rolls"]) == 2 and adv_roll["kept"] == max(adv_roll["rolls"])

    check = engine_bridge.perform_skill_check("Pip", "perception", 10)
    assert check["entity"] == "Pip" and 1 <= check["natural_roll"] <= 20

    save = engine_bridge.perform_saving_throw("Pip", "dexterity", 12)
    assert save["entity"] == "Pip" and save["ability"] == "dexterity"

    atk = engine_bridge.resolve_attack("Pip", "Guard A")
    assert atk["canceled"] is False
    assert atk["outcome"] in ("Hit", "Miss", "Crit", "Crit Miss")

    dmg = engine_bridge.adjust_entity_hp("Guard A", 5, mode="damage", damage_type="fire")
    assert dmg["hp"] <= dmg["max_hp"] - 5

    heal = engine_bridge.adjust_entity_hp("Guard A", 3, mode="heal")
    assert heal["hp"] >= dmg["hp"]


def test_gemini_dm_preserves_thought_signature_and_executes_tools():
    kb = HumblewoodKnowledge()
    cfg = DMConfig(api_key="test-key", model="gemini-4-hydrogen", thinking_level="low")
    session = CampaignSession(model="gemini-4-hydrogen", thinking_level="low")

    captured_calls = []

    # Step 1 model response contains a function_call part with a thought_signature sentinel
    fc_part = types.Part(
        function_call=types.FunctionCall(
            name="spawn_creature",
            args={"creature_name": "Ashsnake", "x": 18, "y": 10},
        ),
        thought_signature=b"sig-round-1",
    )
    first_content = types.Content(role="model", parts=[fc_part])
    first_resp = SimpleNamespace(
        candidates=[SimpleNamespace(content=first_content)],
        function_calls=[fc_part.function_call],
        usage_metadata=SimpleNamespace(prompt_token_count=120, candidates_token_count=20, total_token_count=140),
    )

    # Step 2 model response contains a second tool call for visual GIF
    fc_part_2 = types.Part(
        function_call=types.FunctionCall(
            name="set_scene_visual",
            args={"asset_type": "gif", "asset_name": "Veil of Dusk"},
        ),
        thought_signature=b"sig-round-2",
    )
    second_content = types.Content(role="model", parts=[fc_part_2])
    second_resp = SimpleNamespace(
        candidates=[SimpleNamespace(content=second_content)],
        function_calls=[fc_part_2.function_call],
        usage_metadata=SimpleNamespace(prompt_token_count=160, candidates_token_count=18, total_token_count=178),
    )

    # Step 3 final text response
    final_content = types.Content(
        role="model",
        parts=[types.Part.from_text(text="An ashsnake erupts beneath the ash as dusk falls! What do you do?")],
    )
    final_resp = SimpleNamespace(
        candidates=[SimpleNamespace(content=final_content)],
        function_calls=[],
        usage_metadata=SimpleNamespace(prompt_token_count=200, candidates_token_count=22, total_token_count=222),
    )

    responses = [first_resp, second_resp, final_resp]

    def fake_generate_content(*, model, contents, config):
        captured_calls.append({"model": model, "contents": list(contents), "config": config})
        return responses.pop(0)

    mock_client = SimpleNamespace(models=SimpleNamespace(generate_content=fake_generate_content))
    dm = GeminiDM(knowledge=kb, config=cfg, client_factory=lambda _key: mock_client)

    result = dm.chat(session, "We step into the Scorched Grove.")
    assert "ashsnake" in result["reply"].lower()
    assert len(result["tool_events"]) == 2
    assert result["active_spell_gif"]["name"] == "Veil of Dusk"
    assert result["usage"]["total_tokens"] == 540
    assert result["usage"]["turns"] == 1
    assert any(e["name"] == "Ashsnake" for e in result["entities"])

    # Verify unmodified Content objects (with thought_signature) were passed back!
    assert captured_calls[1]["contents"][1] is first_content
    assert captured_calls[1]["contents"][1].parts[0].thought_signature == b"sig-round-1"
    assert captured_calls[2]["contents"][3] is second_content
    assert captured_calls[2]["contents"][3].parts[0].thought_signature == b"sig-round-2"


def test_fastapi_dm_and_humblewood_routes(monkeypatch):
    client = TestClient(app)

    # Ensure unconfigured state for chat error test
    monkeypatch.setattr(dm_route.dm_service.config, "api_key", None)
    monkeypatch.setattr(dm_route.dm_service, "_runtime_api_key", None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    st = client.get("/api/dm/status")
    assert st.status_code == 200
    assert st.json()["configured"] is False
    assert st.json()["model"] == "gemini-4-hydrogen"

    unconf = client.post("/api/dm/chat", json={"message": "Hello DM"})
    assert unconf.status_code == 400
    assert "GEMINI_API_KEY" in unconf.json()["detail"]

    # Manifest & compendium
    mf = client.get("/api/humblewood/manifest")
    assert mf.status_code == 200 and len(mf.json()["battlemaps"]) == 7

    comp = client.get("/api/humblewood/compendium")
    assert comp.status_code == 200 and len(comp.json()["bestiary"]) == 13 and len(comp.json()["npcs"]) == 33

    # Spawn endpoint
    sp = client.post("/api/humblewood/spawn", json={"creature_name": "Emberbat", "x": 14, "y": 9})
    assert sp.status_code == 200
    assert sp.json()["spawned"]["name"] == "Emberbat"

    # Session start
    started = client.post(
        "/api/dm/session/start",
        json={"hero_name": "Bramble", "hero_race": "Jerbeen", "hero_class": "Rogue", "opening_narration": False},
    )
    assert started.status_code == 200
    assert started.json()["hero"]["race"] == "Jerbeen"

    # Configure model & key in memory, then mock dm.chat
    upd = client.post("/api/dm/config", json={"model": "gemini-3.5-flash-lite", "api_key": "fake-key"})
    assert upd.status_code == 200
    assert upd.json()["configured"] is True
    assert upd.json()["model"] == "gemini-3.5-flash-lite"

    mock_chat = MagicMock(return_value={
        "reply": "Meadowfen bustles with autumn market carts.",
        "tool_events": [],
        "active_scene": {"type": "map", "id": "world", "name": "World", "file": "/humblewood/maps/World-Map.png"},
        "active_spell_gif": None,
        "entities": [],
        "usage": {"prompt_tokens": 50, "output_tokens": 12, "total_tokens": 62, "turns": 1},
        "model": "gemini-3.5-flash-lite",
    })
    monkeypatch.setattr(dm_route.dm_service.dm, "chat", mock_chat)
    chat_res = client.post("/api/dm/chat", json={"message": "I look around Meadowfen."})
    assert chat_res.status_code == 200
    assert "Meadowfen" in chat_res.json()["reply"]
    mock_chat.assert_called_once()
