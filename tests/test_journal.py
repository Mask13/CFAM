from types import SimpleNamespace
from unittest.mock import MagicMock

from app.dm import journal
from app.dm.config import DMConfig
from app.dm.gemini_dm import GeminiDM
from app.dm.knowledge import HumblewoodKnowledge
from app.dm.session import CampaignSession


def _fake_client(text):
    c = MagicMock()
    c.models.generate_content.return_value = SimpleNamespace(
        text=text, usage_metadata=None, candidates=[]
    )
    return c


def test_update_prompt_and_cursor(tmp_path, monkeypatch):
    monkeypatch.setattr(journal, "JOURNALS_DIR", tmp_path)
    s = CampaignSession()
    s.add_message("user", "I save the caravan")
    s.add_message("assistant", "The caravan is safe.")
    assert journal.pending_turns(s) == 1 and journal.needs_update(s, 1)
    client = _fake_client("## Story So Far\n- Saved the caravan")
    assert journal.update_journal(client, s, "m")
    assert "Saved the caravan" in s.journal and s.journal_cursor == 2
    assert journal.pending_turns(s) == 0
    assert (tmp_path / f"{s.session_id}.md").exists()
    assert "CAMPAIGN JOURNAL" in journal.prompt_block(s)
    assert journal.should_inject(s, 15)
    s.journal_last_injected = journal.user_turn_count(s)
    assert not journal.should_inject(s, 15)
    for _ in range(15):
        s.add_message("user", "x")
    assert journal.should_inject(s, 15)
    # the prior journal and new events reach the summarizer
    prompt = client.models.generate_content.call_args.kwargs["contents"][0].parts[0].text
    assert "I save the caravan" in prompt


def test_chat_survives_journal_failure():
    kb = HumblewoodKnowledge()
    cfg = DMConfig(api_key="x")
    cfg.journal_every_turns = 1
    client = MagicMock()
    reply = SimpleNamespace(
        text="Hi", usage_metadata=None,
        candidates=[SimpleNamespace(content=SimpleNamespace(role="model", parts=[SimpleNamespace(text="Hi", function_call=None, function_response=None, thought=False)]))],
    )
    client.models.generate_content.side_effect = [reply, RuntimeError("boom")]
    dm = GeminiDM(knowledge=kb, config=cfg, client_factory=lambda _k: client)
    s = CampaignSession()
    out = dm.chat(s, "hello")
    assert out["reply"]
    assert s.journal == ""


def test_journal_only_injected_at_start_and_interval():
    kb = HumblewoodKnowledge()
    cfg = DMConfig(api_key="x")
    cfg.journal_every_turns = 0
    cfg.journal_read_every_turns = 3
    client = MagicMock()
    reply = SimpleNamespace(
        text="Hi", usage_metadata=None,
        candidates=[SimpleNamespace(content=SimpleNamespace(role="model", parts=[SimpleNamespace(text="Hi", function_call=None, function_response=None, thought=False)]))],
    )
    client.models.generate_content.return_value = reply
    dm = GeminiDM(knowledge=kb, config=cfg, client_factory=lambda _k: client)
    s = CampaignSession()
    s.journal = "- Saved the caravan"
    seen = []
    for i in range(5):
        dm.chat(s, f"turn {i}")
        user_texts = [c.parts[0].text for c in s.gemini_contents if c.role == "user" and c.parts[0].text]
        seen.append(sum("CAMPAIGN JOURNAL" in t for t in user_texts))
    # injected on turn 1, then again on turn 4 (3 turns later); never in the system prompt
    assert seen == [1, 1, 1, 2, 2]
    assert "Saved the caravan" not in str(dm._build_generate_config(s).system_instruction)
