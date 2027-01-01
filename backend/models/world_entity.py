import uuid6
from sqlalchemy import JSON, Boolean, Column, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import synonym

from backend.models.base import Base, TimestampMixin


class WorldScene(Base, TimestampMixin):
    """
    A pre-generated location in the game world.
    """

    __tablename__ = "world_scenes"
    __table_args__ = (
        Index("ix_world_scenes_session_id_id", "session_id", "id"),
        Index("ix_world_scenes_template_id_id", "template_id", "id"),
    )

    pk = Column(Integer, primary_key=True, autoincrement=True)
    id = Column(String(50), nullable=False)  # Unique within an adventure (e.g. "FOREST_START")
    template_id = Column(
        String(36), ForeignKey("adventure_templates.id", ondelete="SET NULL"), nullable=True
    )
    session_id = Column(
        String(36), ForeignKey("game_sessions.id", ondelete="CASCADE"), nullable=True
    )

    label = Column(String(100), nullable=False)  # Human readable name
    description = Column(String(2000), nullable=False)  # Atmospheric description
    image_url = Column(String(255), nullable=True)  # Scene visual link
    # Images for other times of the day, {"dawn" | "dusk" | "night": url}; image_url is the day
    # image and the fallback (engine/rules/scene_image_variants.py).
    image_variants = Column(JSON, nullable=True)
    # Track of the adventure's audio library (AdventureTemplate.audio_tracks) for this scene.
    audio_track_id = Column(String(50), nullable=True)
    # Dice checks the author placed here (engine/checks/authored.py).
    checks = Column(JSON, nullable=True)
    # Copies of an NPC that fill the scene on their own (engine/rules/spawners.py).
    spawners = Column(JSON, nullable=True)
    decorative_objects = Column(JSON, nullable=True)  # Static, non-interactable background details
    on_enter_scene_script = Column(String(5000), nullable=True)
    on_enter_scene_text = Column(String(5000), nullable=True)
    on_leave_scene_script = Column(String(5000), nullable=True)
    on_leave_scene_text = Column(String(5000), nullable=True)
    # Helper functions/constants (like init_script) available to every script run.
    helpers_script = Column(Text, nullable=True)
    dynamic_zone = Column(JSON, nullable=True)
    # Revival point: in respawn mode a fallen protagonist wakes up at the last one reached.
    is_respawn_point = Column(Boolean, nullable=False, default=False, server_default="0")
    # World section (region) of the scene: an id of AdventureTemplate.world_sections, or None.
    section_id = Column(String(50), nullable=True)
    # Fast travel point: once unlocked ("visit": on first entry, "script": by a script only)
    # the player can travel here from anywhere (engine/rules/fast_travel.py).
    is_fast_travel_point = Column(Boolean, nullable=False, default=False, server_default="0")
    fast_travel_unlock = Column(String(20), nullable=False, default="visit", server_default="visit")
    adventure_id = synonym("template_id")


class WorldExit(Base, TimestampMixin):
    """
    A connection between two scenes, with optional lock state.
    """

    __tablename__ = "world_exits"
    __table_args__ = (
        Index("ix_world_exits_session_id_from_scene_id", "session_id", "from_scene_id"),
        Index("ix_world_exits_template_id_from_scene_id", "template_id", "from_scene_id"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid6.uuid7()))
    template_id = Column(
        String(36), ForeignKey("adventure_templates.id", ondelete="SET NULL"), nullable=True
    )
    session_id = Column(
        String(36), ForeignKey("game_sessions.id", ondelete="CASCADE"), nullable=True
    )

    from_scene_id = Column(String(50), nullable=False)
    to_scene_id = Column(String(50), nullable=False)

    label = Column(String(100), nullable=False)  # e.g. "a heavy oak door"
    exit_type = Column(String(20), default="one_way", nullable=False)
    is_locked = Column(Boolean, default=False, nullable=False)
    # The target scene is known from the start (name and image on the exit tile and map),
    # without the player having visited it.
    is_revealed = Column(Boolean, default=False, nullable=False, server_default="0")
    # False: a solo passage; the active companion stays behind when the player uses it.
    companions_allowed = Column(Boolean, default=True, nullable=False, server_default="1")
    # In-game minutes the way takes (None/0 = none) and how the journey is described
    # (engine/rules/travel_time.py).
    travel_minutes = Column(Integer, nullable=True)
    travel_label = Column(String(100), nullable=True)
    # Opening hours and "NPC present" (engine/rules/exit_access.py); None = always open.
    access = Column(JSON, nullable=True)
    # Dice checks the author placed on the way (engine/checks/authored.py).
    checks = Column(JSON, nullable=True)
    lock_description = Column(
        String(255), nullable=True
    )  # e.g. "The door is bolted from the other side."
    code_to_unlock = Column(String(50), nullable=True)
    item_to_unlock = Column(String(50), nullable=True)
    rule_to_unlock = Column(String(500), nullable=True)
    unlock_expression = Column(String(500), nullable=True)
    on_open_exit_script = Column(String(5000), nullable=True)
    on_open_exit_text = Column(String(5000), nullable=True)
    on_exit_used_script = Column(String(5000), nullable=True)
    on_exit_used_text = Column(String(5000), nullable=True)
    on_unlock_success_script = Column(String(5000), nullable=True)
    on_unlock_success_text = Column(String(5000), nullable=True)
    on_unlock_failure_script = Column(String(5000), nullable=True)
    on_unlock_failure_text = Column(String(5000), nullable=True)
    dynamic_zone = Column(JSON, nullable=True)
    adventure_id = synonym("template_id")


class WorldEntity(Base, TimestampMixin):
    """
    An NPC or Object that exists within the world and has a position.
    """

    __tablename__ = "world_entities"
    __table_args__ = (
        Index("ix_world_entities_session_id_id", "session_id", "id"),
        Index("ix_world_entities_template_id_id", "template_id", "id"),
    )

    pk = Column(Integer, primary_key=True, autoincrement=True)
    id = Column(String(50), nullable=False)  # e.g. "OLD_LIBRARIAN"
    template_id = Column(
        String(36), ForeignKey("adventure_templates.id", ondelete="SET NULL"), nullable=True
    )
    session_id = Column(
        String(36), ForeignKey("game_sessions.id", ondelete="CASCADE"), nullable=True
    )

    entity_type = Column(String(20), nullable=False)  # "NPC" or "OBJECT"
    name = Column(String(100), nullable=False)
    description = Column(String(1000), nullable=False)
    appearance = Column(String(300), nullable=True)  # Visual keywords for image prompts

    current_scene_id = Column(String(50), nullable=False)
    spatial_position = Column(String(255), nullable=True)  # e.g. "inside the desk"
    image_url = Column(String(255), nullable=True)

    # Advanced Item Management
    item_type = Column(
        String(50), nullable=True
    )  # e.g. "CONSUMABLE", "WEAPON", "KEY", "STATIC", "TIME_SKIP"
    wearable_slots = Column(JSON, nullable=True)  # e.g. ["Head", "Neck"]
    is_in_inventory = Column(Boolean, default=False, nullable=False)
    is_hidden = Column(Boolean, default=False, nullable=False)
    reveal_rule = Column(
        String(500), nullable=True
    )  # GM rule that triggers reveal (e.g. 'If the prot searches under the table')
    unlock_rule = Column(
        String(500), nullable=True
    )  # Optional hint rule for opening container items

    is_portable = Column(Boolean, default=True, nullable=False)
    combination_ingredients = Column(JSON, nullable=True)  # List of entity IDs
    reveals_item_id = Column(String(50), nullable=True)
    is_final_state = Column(Boolean, default=False, nullable=False)
    state_comment = Column(String(1000), nullable=True)

    # NPC Specific Fields
    npc_type = Column(String(50), nullable=True)  # HUMANOID, ANIMAL, MONSTER, BEING
    movement_type = Column(String(50), nullable=True)  # STATIONARY, MOVABLE
    moveable = Column(Boolean, default=False, nullable=False)  # Whether NPC can move between scenes
    allowed_scenes = Column(
        JSON, default=list, nullable=True
    )  # Allowed scenes list; empty/null = all scenes
    notes = Column(
        String(1000), nullable=True
    )  # Dynamic status/condition notes for GM and narration
    goal = Column(String(1000), nullable=True)
    character = Column(String(1000), nullable=True)
    hp = Column(
        JSON, nullable=True
    )  # Store as JSON to allow for {current: 10, max: 10} or similar if needed, or just Integer. User asked for Hitpoints.
    # Actually, let's keep it simple as Integers since user said "Hitpoints, Mana, Stamina"
    hp = Column(Integer, nullable=True)
    max_hp = Column(Integer, nullable=True)
    mana = Column(Integer, nullable=True)
    max_mana = Column(Integer, nullable=True)
    stamina = Column(Integer, nullable=True)
    max_stamina = Column(Integer, nullable=True)
    voice = Column(String(50), nullable=True)  # Optional Google TTS voice for this NPC

    # Stat Modifiers
    stat_modifier_strength = Column(Integer, nullable=True)
    stat_modifier_dexterity = Column(Integer, nullable=True)
    stat_modifier_intelligence = Column(Integer, nullable=True)
    stat_modifier_wisdom = Column(Integer, nullable=True)
    stat_modifier_charisma = Column(Integer, nullable=True)
    stat_modifier_armor_class = Column(Integer, nullable=True)
    is_attackable = Column(Boolean, default=True, nullable=False)
    is_killable = Column(Boolean, default=True, nullable=False)

    # Optional state, e.g. NPC inventory: [{"name": "Key", "id": "BRONZE_KEY"}]
    inventory = Column(JSON, default=list, nullable=False)
    metadata_json = Column(JSON, default=dict, nullable=False)  # For stats or dynamic state
    adventure_id = synonym("template_id")
