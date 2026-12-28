"""FastAPI routes for the Gemini Humblewood AI Dungeon Master."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.dm import engine_bridge, journal, saves
from app.dm.config import DMConfig, SUPPORTED_MODELS
from app.dm.gemini_dm import GeminiDM
from app.dm.knowledge import HumblewoodKnowledge
from app.dm.session import CampaignSession, DEFAULT_SCENE

router = APIRouter(prefix="/dm", tags=["dm"])


class DMService:
    """In-memory singleton holding shared knowledge store, config, active session, and DM."""

    def __init__(self) -> None:
        self.config = DMConfig()
        self.knowledge = HumblewoodKnowledge()
        self.dm = GeminiDM(knowledge=self.knowledge, config=self.config)
        self.session = CampaignSession(
            model=self.config.model,
            thinking_level=self.config.normalize_thinking_level(self.config.model),
        )
        self._runtime_api_key: Optional[str] = None

    def is_configured(self) -> bool:
        return bool(self.config.resolve_api_key(self._runtime_api_key))

    def get_api_key(self) -> Optional[str]:
        return self.config.resolve_api_key(self._runtime_api_key)

    def reset_session(
        self,
        *,
        adventure_part: int = 1,
        location: str = "Meadowfen",
    ) -> CampaignSession:
        self.session = CampaignSession(
            model=self.session.model,
            thinking_level=self.session.thinking_level,
            current_location=location,
            adventure_part=adventure_part,
            active_scene=dict(DEFAULT_SCENE),
        )
        return self.session


dm_service = DMService()


class DMConfigUpdateRequest(BaseModel):
    model: Optional[str] = None
    thinking_level: Optional[str] = None
    current_location: Optional[str] = None
    adventure_part: Optional[int] = Field(default=None, ge=0, le=5)
    api_key: Optional[str] = None


class DMStartSessionRequest(BaseModel):
    hero_name: Optional[str] = "Pip"
    hero_race: Optional[str] = "Corvum"
    hero_class: Optional[str] = "Ranger"
    hero_level: int = Field(default=1, ge=1, le=20)
    adventure_part: int = Field(default=1, ge=0, le=5)
    location: str = "Meadowfen"
    clear_test_entities: bool = False
    opening_narration: bool = False


class DMChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    model: Optional[str] = None


@router.get("/status")
async def get_dm_status() -> Dict[str, Any]:
    s = dm_service.session
    return {
        "configured": dm_service.is_configured(),
        "model": s.model,
        "thinking_level": s.thinking_level,
        "supported_models": SUPPORTED_MODELS,
        "session_id": s.session_id,
        "current_location": s.current_location,
        "adventure_part": s.adventure_part,
        "active_scene": s.active_scene,
        "active_spell_gif": s.active_spell_gif,
        "usage": s.usage,
    }


@router.post("/config")
async def update_dm_config(req: DMConfigUpdateRequest) -> Dict[str, Any]:
    s = dm_service.session
    if req.model:
        s.model = req.model.strip()
        dm_service.config.model = s.model
        if not req.thinking_level:
            s.thinking_level = dm_service.config.normalize_thinking_level(s.model)
    if req.thinking_level:
        s.thinking_level = dm_service.config.normalize_thinking_level(
            s.model, req.thinking_level
        )
        dm_service.config.thinking_level = s.thinking_level
    if req.current_location:
        s.current_location = req.current_location.strip()
    if req.adventure_part is not None:
        s.adventure_part = req.adventure_part
    if req.api_key is not None:
        # Held in memory only — never written to disk or git
        dm_service._runtime_api_key = req.api_key.strip() or None
    return await get_dm_status()


@router.get("/session")
async def get_dm_session() -> Dict[str, Any]:
    data = dm_service.session.to_public_dict()
    data["configured"] = dm_service.is_configured()
    data["entities"] = engine_bridge.get_battlefield_state()
    return data


@router.post("/session/start")
async def start_dm_session(req: DMStartSessionRequest) -> Dict[str, Any]:
    if req.clear_test_entities:
        engine_bridge.clear_all_entities()

    session = dm_service.reset_session(
        adventure_part=req.adventure_part,
        location=req.location,
    )

    hero_info: Optional[Dict[str, Any]] = None
    if req.hero_name:
        hero_info = engine_bridge.create_humblewood_hero(
            knowledge=dm_service.knowledge,
            name=req.hero_name,
            race=req.hero_race or "Corvum",
            role_class=req.hero_class or "Ranger",
            level=req.hero_level,
            position=(16, 9),
        )

    opening_result: Optional[Dict[str, Any]] = None
    if req.opening_narration and dm_service.is_configured():
        prompt = (
            f"Begin Humblewood Adventure Part {req.adventure_part} in {req.location}. "
            f"The player character is {hero_info['name']}, a level {hero_info['level']} "
            f"{hero_info['race']} {hero_info['class']}. Use lookup_adventure_module briefly "
            f"to ground the opening scene, set the World map visual, and give a concise opening."
            if hero_info
            else f"Begin Humblewood Adventure Part {req.adventure_part} in {req.location}."
        )
        try:
            opening_result = dm_service.dm.chat(
                session=session,
                user_message=prompt,
                api_key_override=dm_service._runtime_api_key,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=500, detail=f"Gemini DM error: {exc}"
            ) from exc
    else:
        welcome = (
            f"Welcome to Humblewood! Campaign initialized for **Part {req.adventure_part}** "
            f"in **{req.location}**"
            + (
                f" with **{hero_info['name']}** ({hero_info['race']} {hero_info['class']}, "
                f"HP {hero_info['hp']}, AC {hero_info['ac']})."
                if hero_info
                else "."
            )
            + " Tell the DM what you do to begin!"
        )
        session.add_message("assistant", welcome)

    return {
        "session": session.to_public_dict(),
        "hero": hero_info,
        "opening": opening_result,
        "entities": engine_bridge.get_battlefield_state(),
    }


@router.post("/chat")
async def chat_with_dm(req: DMChatRequest) -> Dict[str, Any]:
    if not dm_service.is_configured():
        raise HTTPException(
            status_code=400,
            detail=(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in .env "
                "or enter your API key in the DM panel."
            ),
        )
    if req.model:
        dm_service.session.model = req.model.strip()

    try:
        result = dm_service.dm.chat(
            session=dm_service.session,
            user_message=req.message.strip(),
            api_key_override=dm_service._runtime_api_key,
        )
        try:  # autosave so a restart never loses the story/journal (load "autosave")
            saves.save_campaign(dm_service.session, "autosave")
        except Exception:
            pass
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gemini DM error: {exc}") from exc


class SaveRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)


class LoadRequest(BaseModel):
    slug: str


@router.get("/saves")
async def list_campaign_saves() -> Dict[str, Any]:
    return {"saves": saves.list_saves()}


@router.post("/saves")
async def save_campaign(req: SaveRequest) -> Dict[str, Any]:
    return saves.save_campaign(dm_service.session, req.name)


@router.post("/saves/load")
async def load_campaign(req: LoadRequest) -> Dict[str, Any]:
    try:
        dm_service.session = saves.load_campaign(
            req.slug,
            dm_service.knowledge,
            dm_service.session,
            max_history=dm_service.config.max_history_messages,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    data = dm_service.session.to_public_dict()
    data["configured"] = dm_service.is_configured()
    data["entities"] = engine_bridge.get_battlefield_state()
    return data


@router.delete("/saves/{slug}")
async def delete_campaign_save(slug: str) -> Dict[str, Any]:
    if not saves.delete_save(slug):
        raise HTTPException(status_code=404, detail="Save not found")
    return {"deleted": slug}


class JournalUpdateRequest(BaseModel):
    journal: str = Field(default="", max_length=journal.MAX_JOURNAL_CHARS)


def _journal_payload() -> Dict[str, Any]:
    s = dm_service.session
    return {
        "journal": s.journal,
        "pending_turns": journal.pending_turns(s),
        "every_turns": dm_service.config.journal_every_turns,
        "model": dm_service.config.journal_model,
    }


@router.get("/journal")
async def get_journal() -> Dict[str, Any]:
    return _journal_payload()


@router.put("/journal")
async def put_journal(req: JournalUpdateRequest) -> Dict[str, Any]:
    """Let the player hand-edit the journal (it is the DM's long-term memory)."""
    dm_service.session.journal = req.journal.strip()
    journal.write_md(dm_service.session)
    return _journal_payload()


@router.post("/journal/refresh")
async def refresh_journal() -> Dict[str, Any]:
    if not dm_service.is_configured():
        raise HTTPException(status_code=400, detail="GEMINI_API_KEY is not configured.")
    s = dm_service.session
    client = dm_service.dm.client_factory(dm_service.get_api_key())
    try:
        journal.update_journal(client, s, dm_service.config.journal_model)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Journal update failed: {exc}") from exc
    return _journal_payload()
