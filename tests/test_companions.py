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
