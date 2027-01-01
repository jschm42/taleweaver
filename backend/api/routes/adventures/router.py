from fastapi import APIRouter

# Registers the Play-Agent unlock port (engine/turn/player_unlock_port.py).
from backend.api.routes.adventures import player_unlocks  # noqa: F401
from backend.api.routes.adventures.agent_routes import router as agent_router
from backend.api.routes.adventures.assets import router as assets_router
from backend.api.routes.adventures.blueprint_routes import router as blueprint_router
from backend.api.routes.adventures.chat_history import router as chat_history_router
from backend.api.routes.adventures.cloning import router as cloning_router
from backend.api.routes.adventures.cutscene_routes import router as cutscene_router
from backend.api.routes.adventures.dialog_routes import router as dialog_router
from backend.api.routes.adventures.dice_routes import router as dice_router
from backend.api.routes.adventures.editor import router as editor_router
from backend.api.routes.adventures.editor_audio import router as editor_audio_router
from backend.api.routes.adventures.editor_entity_transfer import (
    router as editor_entity_transfer_router,
)
from backend.api.routes.adventures.editor_npc_combat import router as editor_npc_combat_router
from backend.api.routes.adventures.editor_npc_companion import (
    router as editor_npc_companion_router,
)
from backend.api.routes.adventures.editor_npc_profile import router as editor_npc_profile_router
from backend.api.routes.adventures.editor_special_actions import (
    router as editor_special_actions_router,
)
from backend.api.routes.adventures.editor_talents import router as editor_talents_router
from backend.api.routes.adventures.expansion_routes import router as expansion_router
from backend.api.routes.adventures.gameplay import router as gameplay_router
from backend.api.routes.adventures.generation_request import router as generation_request_router
from backend.api.routes.adventures.hero_routes import router as hero_router
from backend.api.routes.adventures.hint_routes import router as hint_router
from backend.api.routes.adventures.imports import router as imports_router
from backend.api.routes.adventures.library import router as library_router
from backend.api.routes.adventures.library_sources import router as library_sources_router
from backend.api.routes.adventures.new_hero_portrait import router as new_hero_portrait_router
from backend.api.routes.adventures.premise_routes import router as premise_router
from backend.api.routes.adventures.session_debug_exports import (
    router as session_debug_exports_router,
)
from backend.api.routes.adventures.sessions import router as sessions_router
from backend.api.routes.adventures.templates import router as templates_router
from backend.api.routes.adventures.travel_routes import router as travel_router

router = APIRouter(prefix="/adventures")

# Include sub-routers in order of specificity.
# 1. Static paths: imports (/import, /check-defaults) and the adventure library
#    (/library/...). Must precede the templates router, whose /{template_id}
#    would otherwise swallow /library/... requests.
router.include_router(imports_router)
router.include_router(blueprint_router)
router.include_router(library_router)
router.include_router(library_sources_router)

# 2. Assets (specific paths like /{template_id}/visuals/...)
router.include_router(assets_router)

# 3. Sessions (specific paths like /sessions)
router.include_router(sessions_router)
router.include_router(hero_router)
router.include_router(new_hero_portrait_router)

# 4. Editor (specific paths like /{template_id}/editor/...)
router.include_router(editor_router)
router.include_router(editor_special_actions_router)
router.include_router(editor_npc_combat_router)
router.include_router(editor_npc_companion_router)
router.include_router(editor_npc_profile_router)
router.include_router(editor_talents_router)
router.include_router(editor_entity_transfer_router)
router.include_router(editor_audio_router)

# 5. Cloning (specific paths like /{template_id}/duplicate and /{template_id}/copy)
router.include_router(cloning_router)

# 6. Templates (parameterized paths like /{template_id})
router.include_router(premise_router)
router.include_router(generation_request_router)
router.include_router(templates_router)

# 7. Gameplay (parameterized paths like /{game_id}/chat)
router.include_router(gameplay_router)
router.include_router(hint_router)
router.include_router(session_debug_exports_router)
router.include_router(chat_history_router)
router.include_router(dice_router)
router.include_router(dialog_router)
router.include_router(cutscene_router)
router.include_router(travel_router)
router.include_router(expansion_router)
router.include_router(agent_router)
