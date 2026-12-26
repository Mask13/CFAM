"""Rolling campaign journal: a bullet-point markdown baseline kept alongside the last N messages.

A cheap model periodically folds new transcript into the journal. The journal is injected into
the DM's system prompt every turn, so older events are never forgotten when they roll out of the
short chat window. It is saved with campaigns and also written to ``data/journals/<id>.md``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from google.genai import types

from app.dm.session import CampaignSession

JOURNALS_DIR = Path(__file__).resolve().parents[2] / "data" / "journals"
MAX_JOURNAL_CHARS = 6000

JOURNAL_SYSTEM = """You maintain the running campaign journal for a D&D 5e Humblewood campaign.
You receive the CURRENT JOURNAL (may be empty) and NEW EVENTS from the transcript. Return the full UPDATED JOURNAL in markdown, as terse bullet points only, using exactly these sections:

## Party & Hero
## Companions (status, attitude, notable moments)
## Story So Far (chronological key events, decisions, outcomes)
## NPCs & Factions Met
## Locations Visited
## Open Threads & Goals
## Inventory, Rewards & Conditions
## Promises, Secrets & Player Knowledge

Rules: keep facts only (no flavor prose), merge duplicates, drop trivia, keep what players actually learned (never add DM-only spoilers they have not discovered), compress old events more than recent ones, and stay under roughly 700 words. Output only the markdown."""


def journal_path(session: CampaignSession) -> Path:
    return JOURNALS_DIR / f"{session.session_id}.md"


def write_md(session: CampaignSession) -> Optional[Path]:
    if not session.journal.strip():
        return None
    JOURNALS_DIR.mkdir(parents=True, exist_ok=True)
    p = journal_path(session)
    p.write_text(f"# Campaign Journal ({session.session_id})\n\n{session.journal.strip()}\n", encoding="utf-8")
    return p


def pending_turns(session: CampaignSession) -> int:
    return sum(1 for m in session.messages[session.journal_cursor:] if m.get("role") == "user")


def needs_update(session: CampaignSession, every: int) -> bool:
    return every > 0 and pending_turns(session) >= every


def prompt_block(session: CampaignSession) -> str:
    text = session.journal.strip()
    if not text:
        return ""
    return (
        "\n\n[CAMPAIGN JOURNAL — established canon from earlier in the campaign. Treat it as your memory "
        "and stay consistent with it; never recite it to the player or reveal undiscovered secrets. "
        "Recent chat is the newest information.]\n" + text + "\n[END JOURNAL]"
    )


def _format_events(messages: List[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for m in messages:
        who = "PLAYER" if m.get("role") == "user" else "DM"
        lines.append(f"{who}: {m.get('text', '').strip()}")
        for ev in m.get("tool_events") or []:
            if ev.get("tool") in ("spawn_creature", "resolve_attack", "adjust_entity_hp",
                                  "update_companion", "set_scene_visual", "perform_skill_check",
                                  "perform_saving_throw"):
                lines.append(f"  [{ev['tool']}] {json.dumps(ev.get('result'), default=str)[:240]}")
    return "\n".join(lines)


def update_journal(client: Any, session: CampaignSession, model: str) -> bool:
    """Fold unsummarized messages into the journal. Returns True if the journal changed."""
    new_msgs = session.messages[session.journal_cursor:]
    if not new_msgs:
        return False
    prompt = (
        f"CURRENT JOURNAL:\n{session.journal.strip() or '(empty)'}\n\n"
        f"CURRENT LOCATION: {session.current_location} | ADVENTURE PART: {session.adventure_part}\n\n"
        f"NEW EVENTS:\n{_format_events(new_msgs)}"
    )
    response = client.models.generate_content(
        model=model,
        contents=[types.Content(role="user", parts=[types.Part.from_text(text=prompt)])],
        config=types.GenerateContentConfig(
            system_instruction=JOURNAL_SYSTEM,
            temperature=0.2,
            max_output_tokens=2048,
        ),
    )
    usage = getattr(response, "usage_metadata", None)
    if usage is not None:
        session.record_usage(
            prompt_tokens=getattr(usage, "prompt_token_count", 0) or 0,
            output_tokens=getattr(usage, "candidates_token_count", 0) or 0,
            total_tokens=getattr(usage, "total_token_count", 0) or 0,
        )
    text = (getattr(response, "text", None) or "").strip()
    if not text:
        return False
    session.journal = text[:MAX_JOURNAL_CHARS]
    session.journal_cursor = len(session.messages)
    write_md(session)
    return True


def user_turn_count(session: CampaignSession) -> int:
    return sum(1 for m in session.messages if m.get("role") == "user")


def should_inject(session: CampaignSession, read_every: int) -> bool:
    """Show the DM the journal at the start of a session, then every ``read_every`` player turns."""
    if not session.journal.strip():
        return False
    if session.journal_last_injected is None:
        return True
    return read_every > 0 and user_turn_count(session) - session.journal_last_injected >= read_every
