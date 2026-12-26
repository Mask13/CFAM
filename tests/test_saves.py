from fastapi.testclient import TestClient

from app.api.routes import dm as dm_route
from app.dm import companions, engine_bridge, saves
from app.dm.knowledge import HumblewoodKnowledge
from app.main import app


def test_save_and_load_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    engine_bridge.clear_all_entities()
    c = TestClient(app)
    k = HumblewoodKnowledge()

    c.post("/api/dm/session/start", json={"hero_name": "Pip", "location": "Alderheart"})
    companions.recruit(dm_route.dm_service.session, k, "havel")
    s = dm_route.dm_service.session
    s.add_message("user", "hello")
    s.add_message("assistant", "[Havel of the Autumn Moon]: \"Well met.\"")
    s.companions["havel"]["notes"].append("Met in Alderheart")
    havel = engine_bridge.find_entity(s.companions["havel"]["entity_uuid"])
    havel.health.damage_taken = 5

    r = c.post("/api/dm/saves", json={"name": "Test Run!"})
    assert r.status_code == 200 and r.json()["slug"] == "test-run"

    engine_bridge.clear_all_entities()
    dm_route.dm_service.reset_session(location="Meadowfen")
    assert c.get("/api/dm/saves").json()["saves"][0]["turns"] == 1

    r = c.post("/api/dm/saves/load", json={"slug": "test-run"})
    assert r.status_code == 200
    data = r.json()
    assert data["current_location"] == "Alderheart"
    names = {e["name"] for e in data["entities"]}
    assert {"Pip", "Havel of the Autumn Moon"} <= names
    ns = dm_route.dm_service.session
    assert ns.companions["havel"]["notes"] == ["Met in Alderheart"]
    new_havel = engine_bridge.find_entity(ns.companions["havel"]["entity_uuid"])
    assert new_havel is not None and new_havel.health.damage_taken == 5
    assert ns.gemini_contents and ns.gemini_contents[0].role == "user"

    assert c.delete("/api/dm/saves/test-run").status_code == 200
    assert c.post("/api/dm/saves/load", json={"slug": "nope"}).status_code == 404
