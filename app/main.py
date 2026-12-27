from fastapi import FastAPI
import uvicorn
from uuid import uuid4
import sys
import os
from fastapi.middleware.cors import CORSMiddleware

# Add the parent directory to sys.path to allow importing from dnd package
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import entity registry and entities
from dnd.entity import Entity
from dnd.core.events import EventQueue
from dnd.monsters.circus_fighter import create_warrior
from dnd.core.base_tiles import floor_factory, wall_factory, water_factory

# Import API routers
from app.api.routes.entities import router as entities_router
from app.api.routes.equipment import router as equipment_router
from app.api.routes.events import router as events_router
from app.api.routes.tiles import router as tiles_router
from app.api.routes.dm import router as dm_router
from app.api.routes.humblewood import router as humblewood_router
from app.api.routes.tts import router as tts_router
from app.api.routes.companions import router as companions_router

# Create FastAPI application
app = FastAPI(
    title="CFAM — Humblewood DnD Engine API",
    description="API for the Humblewood D&D 5e engine and Gemini AI Dungeon Master",
    version="0.2.0"
)

# Configure CORS middleware (localhost + common private LAN ranges for phone testing)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(entities_router, prefix="/api")
app.include_router(equipment_router, prefix="/api")
app.include_router(events_router, prefix="/api")
app.include_router(tiles_router, prefix="/api")
app.include_router(dm_router, prefix="/api")
app.include_router(humblewood_router, prefix="/api")
app.include_router(tts_router, prefix="/api")
app.include_router(companions_router, prefix="/api")

# Serve built React frontend from ui/dist when available (single-server / Termux mode)
from pathlib import Path
from fastapi import HTTPException
from fastapi.responses import FileResponse

_UI_DIST = Path(__file__).resolve().parent.parent / "ui" / "dist"
if _UI_DIST.is_dir():
    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (_UI_DIST / full_path).resolve()
        if full_path and candidate.is_file() and _UI_DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        index_file = _UI_DIST / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail="UI build not found")

# Initialize test entities
@app.on_event("startup")
def initialize_test_entities():
    """Create test entities on startup"""
    q=EventQueue()
    
    # Create a warrior from circus_fighter.py
    warrior_uuid = uuid4()
    warrior = create_warrior(source_id=warrior_uuid, proficiency_bonus=2, name="Spiky Clown", position=(16,8),sprite_name="death_knight.png")
    
    # Create a second entity for testing
    rogue_uuid = uuid4()
    blinded_rogue = create_warrior(source_id=rogue_uuid, proficiency_bonus=3, name="Blinded Pirate",blinded=True, position=(17,9),sprite_name="deep_elf_fighter_new.png")
    warrior.senses.add_entity(rogue_uuid,blinded_rogue.senses.position)
    
    blinded_rogue.senses.add_entity(warrior_uuid,warrior.senses.position)
    warrior.set_target_entity(blinded_rogue.uuid)
    blinded_rogue.set_target_entity(warrior.uuid)
    print(f"Created test entities with UUIDs:")
    print(f"- Test Warrior: {warrior_uuid} with target {warrior.target_entity_uuid}")
    print(f"- Test Rogue: {rogue_uuid} with target {blinded_rogue.target_entity_uuid}")
    floor_14_8 = floor_factory((14,8))
    floor_14_9 = floor_factory((14,9))
    wall_15_8 = wall_factory((15,8))
    wall_15_9 = wall_factory((15,9))
    floor_16_8 = floor_factory((16,8))
    floor_17_9 = floor_factory((17,9))
    floor_16_9 = floor_factory((16,9))
    floor_17_8 = floor_factory((17,8))
    wall_25_25 = wall_factory((32,32))
    Entity.update_all_entities_senses()
# Run the app with uvicorn
if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True) 