from app.dm import companions, engine_bridge
from app.dm.knowledge import HumblewoodKnowledge
from app.dm.session import CampaignSession


def test_recruit_memory_prompt_dismiss():
    engine_bridge.clear_all_entities()
    k = HumblewoodKnowledge()
    s = CampaignSession()
    assert all(companions.get_companion(c["id"]) for c in companions.load_roster())
    assert companions.prompt_block(s) == ""

    res = companions.recruit(s, k, "havel")
    assert res["entity"]["name"] == "Havel of the Autumn Moon"
    assert any(e["name"].startswith("Havel") for e in engine_bridge.get_battlefield_state())

    companions.update_memory(s, "Havel", note="Party saved Tevor", attitude_delta=9)
    assert s.companions["havel"]["attitude"] == 5
    block = companions.prompt_block(s)
    assert "Havel" in block and "Party saved Tevor" in block and "update_companion" in block

    for cid in ("tevor", "ysolde"):
        companions.recruit(s, k, cid)
    try:
        companions.recruit(s, k, "quill")
        assert False, "party should be full"
    except ValueError:
        pass

    companions.dismiss(s, "havel")
    assert "havel" not in s.companions
    assert not any(e["name"].startswith("Havel") for e in engine_bridge.get_battlefield_state())


def test_party_balance_scaling():
    engine_bridge.clear_all_entities()
    k = HumblewoodKnowledge()
    s = CampaignSession()
    engine_bridge.create_humblewood_hero(k, "Pip", level=2)

    solo = companions.party_balance(s, k)
    assert solo["hero_level"] == 2
    assert solo["companion_count"] == 0
    assert solo["tier"] == "underpowered"
    assert solo["encounter_multiplier"] == 0.5
    block = companions.balance_prompt_block(s, k)
    assert "ENCOUNTER BALANCING" in block and "underpowered" in block

    companions.recruit(s, k, "havel")  # CR 2
    with_havel = companions.party_balance(s, k)
    assert with_havel["total_companion_cr"] == 2.0
    assert with_havel["equivalent_pcs"] == 3.0
    assert with_havel["tier"] == "balanced"

    companions.recruit(s, k, "ysolde")  # CR 3
    companions.recruit(s, k, "quill")   # CR 3
    full = companions.party_balance(s, k)
    assert full["total_companion_cr"] == 8.0
    assert full["equivalent_pcs"] == 9.0
    assert full["tier"] == "overpowered"
    assert full["encounter_multiplier"] == 2.0
    assert "ysolde" in companions.balance_prompt_block(s, k).lower()

