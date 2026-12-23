"""FastAPI routes for browsing Humblewood assets, compendium data, and spawning entities."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.api.routes.dm import dm_service
from app.dm import engine_bridge

router = APIRouter(prefix="/humblewood", tags=["humblewood"])


class SpawnCreatureRequest(BaseModel):
    creature_name: str
    display_name: Optional[str] = None
    x: int = 16
    y: int = 10
    sprite_name: Optional[str] = None


@router.get("/manifest")
async def get_humblewood_manifest() -> Dict[str, Any]:
    return dm_service.knowledge.get_manifest()


@router.get("/compendium")
async def get_humblewood_compendium() -> Dict[str, Any]:
    return dm_service.knowledge.get_compendium_summary()


@router.get("/search")
async def search_humblewood(
    q: str = Query(..., min_length=1),
    category: Optional[str] = Query(None),
    limit: int = Query(6, ge=1, le=20),
) -> Dict[str, Any]:
    hits = dm_service.knowledge.search_lore(
        query=q, category=category, include_adventure=False, limit=limit
    )
    return {"query": q, "results": hits}


@router.post("/spawn")
async def spawn_creature(req: SpawnCreatureRequest) -> Dict[str, Any]:
    try:
        spawned = engine_bridge.spawn_humblewood_creature(
            knowledge=dm_service.knowledge,
            creature_name=req.creature_name,
            display_name=req.display_name,
            position=(req.x, req.y),
            sprite_name=req.sprite_name,
        )
        return {"spawned": spawned, "entities": engine_bridge.get_battlefield_state()}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
