"""Routes for managing NPC party companions."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.routes.dm import dm_service
from app.dm import companions, engine_bridge

router = APIRouter(prefix="/companions", tags=["companions"])


class CompanionRef(BaseModel):
    companion: str


@router.get("")
async def list_companions() -> Dict[str, Any]:
    return {
        "max_party": companions.MAX_PARTY,
        "companions": companions.public_roster(dm_service.session),
        "party_balance": companions.party_balance(dm_service.session, dm_service.knowledge),
    }


@router.post("/recruit")
async def recruit_companion(req: CompanionRef) -> Dict[str, Any]:
    try:
        result = companions.recruit(dm_service.session, dm_service.knowledge, req.companion)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {**result, "entities": engine_bridge.get_battlefield_state()}


@router.post("/dismiss")
async def dismiss_companion(req: CompanionRef) -> Dict[str, Any]:
    try:
        result = companions.dismiss(dm_service.session, req.companion)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {**result, "entities": engine_bridge.get_battlefield_state()}
