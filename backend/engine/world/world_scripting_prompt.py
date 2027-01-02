"""Scripting / trigger instructions for the world builder (LLM world generation).

The trigger catalogue below mirrors what the gameplay engine actually executes:

* Top-level ``scripts`` (see ``WorldScriptSchema``) are dispatched by the script runner
  for ``on_turn_start``, ``on_enter_scene``, ``on_interact``, ``on_logic_pass_done``,
  ``on_narration_done``, ``on_turn_end`` and ``on_time_reached`` (target = elapsed time).
* Inline ``on_*_script`` / ``on_*_text`` fields on entities are executed by the turn
  state applier (``turn_state_applier.py`` / ``turn_interactions.py``).
* Sequence ``soft_rules`` are judged by the GM and run by the soft rule guard
  (``engine/rules/soft_rules.py``); ``tw.dialog`` choice handlers live in ``init_script``
  or a scene's / sequence's ``helpers_script`` (``engine/scripting/dialog.py``,
  ``scene_helpers.py``).

Keep this catalogue in sync with ``docs/scripting_engine.md``.
"""

# (trigger, when it fires, target_id meaning)
TOP_LEVEL_TRIGGERS: tuple[tuple[str, str, str], ...] = (
    ("on_init", "once when the adventure session is first created", "None (global)"),
    ("on_turn_start", "before every turn is processed", "None (global)"),
    ("on_enter_scene", "when the protagonist enters a scene", "scene ID (or None for any scene)"),
    (
        "on_interact",
        "when the protagonist examines/attacks/talks to/manipulates an entity",
        "NPC or object ID (or None for any entity)",
    ),
    (
        "on_logic_pass_done",
        "after game mechanics and state changes are evaluated, before narration generation",
        "None (global)",
    ),
    ("on_narration_done", "after narrative generation completes", "None (global)"),
    ("on_turn_end", "after narration and state changes of every turn", "None (global)"),
    (
        "on_time_reached",
        "once, when the in-game clock reaches the target time (elapsed since the start)",
        "Elapsed in-game time, e.g. '90' or '2h 30m' (required)",
    ),
    (
        "on_respawn",
        "respawn mode only: after a protagonist who fell to 0 HP woke up at the revival point "
        "(penalties, a healer's line, healing the enemies)",
        "None (global)",
    ),
    (
        "on_rest",
        "after every rest or time skip (/rest with a duration, a TIME_SKIP item); "
        "`rest` is in scope: {minutes (negative when time went back), is_rewind, interrupted, "
        "item_id, label}",
        "TIME_SKIP item id (or None for every rest)",
    ),
    (
        "on_conversation_heard",
        "once the protagonist overheard an NPC conversation topic (conversation_topics)",
        "Topic id (or None for any topic)",
    ),
    (
        "on_enter_section",
        "when the protagonist enters a scene of another world section (region), after its "
        "on_enter_scene scripts (a region's welcome, weather, danger)",
        "Section id (or None for every region)",
    ),
    (
        "on_leave_section",
        "when the protagonist leaves a world section (region) for another one",
        "Section id (or None for every region)",
    ),
)

# Entity kind -> ((trigger base name, description), ...). Every base name has a
# `<base>_script` and a `<base>_text` field on the matching schema.
INLINE_TRIGGERS: dict[str, tuple[tuple[str, str], ...]] = {
    "OBJECTS": (
        ("on_pickup", "the item is taken into the inventory"),
        ("on_drop", "the item is dropped"),
        (
            "on_interact",
            "the protagonist inspects, uses, pushes or tampers with the object (also fixed objects)",
        ),
        ("on_equip", "the item is equipped (only WEAPON/WEARABLE items)"),
        ("on_unequip", "the item is unequipped (only WEAPON/WEARABLE items)"),
        ("on_read", "the readable item is inspected or read (only READABLE items)"),
        (
            "on_unlock_success",
            "container is successfully unlocked (only CONTAINER/CONTAINER_SWITCH items)",
        ),
        (
            "on_unlock_failure",
            "container unlock fails or is blocked by guard (only CONTAINER/CONTAINER_SWITCH items)",
        ),
        (
            "on_items_added",
            "the player puts items from the inventory into this container (only CONTAINER/"
            "CONTAINER_SWITCH items; `added_items` and `added_item_ids` are in scope)",
        ),
        (
            "on_items_removed",
            "the player takes or drops items out of this container (only CONTAINER/"
            "CONTAINER_SWITCH items; `removed_items` and `removed_item_ids` are in scope)",
        ),
        ("on_craft_success", "the recipe is crafted (only CONSTRUCTABLE recipes)"),
        (
            "on_craft_failure",
            "recipe crafting fails or is blocked by guard (only CONSTRUCTABLE recipes)",
        ),
    ),
    "SCENES": (
        ("on_enter_scene", "the protagonist enters this scene"),
        ("on_leave_scene", "the protagonist leaves this scene"),
    ),
    "EXITS": (
        ("on_exit_used", "the protagonist traverses or uses this exit"),
        ("on_open_exit", "this exit is opened/traversed"),
        ("on_unlock_success", "this exit is successfully unlocked"),
        ("on_unlock_failure", "this exit unlock fails or is blocked by guard"),
    ),
    "NPCS": (
        ("on_defeat", "the NPC is defeated"),
        ("on_protagonist_enters_scene", "the protagonist enters the scene containing this NPC"),
        ("on_interact", "the protagonist talks to, inspects or otherwise interacts with this NPC"),
        (
            "on_receive_item",
            "the protagonist gives this NPC one or more items; `received_items` and "
            "`received_item_ids` are in scope",
        ),
        (
            "on_recruit_success",
            "the player recruited this companion NPC with its Recruit action (recruit_mode "
            "INSTANT or ITEM); `offered_item_id` is in scope",
        ),
        (
            "on_recruit_failure",
            "the player offered a recruit-mode ITEM companion the wrong item or none; "
            "`offered_item_id` is in scope",
        ),
    ),
    "PROTAGONIST": (
        ("on_hp_change", "the protagonist HP changes (e.g. damaged or healed)"),
        ("on_status_change", "the protagonist status effects change"),
    ),
    "SEQUENCES": (
        ("on_start_sequence", "this chapter sequence becomes active"),
        ("on_end_sequence", "this chapter sequence is completed"),
    ),
    "SPECIAL_ACTIONS (entries of protagonist/NPC special_actions)": (
        ("on_success", "the special attack's d20 success roll succeeds (`special` dict in scope)"),
        ("on_failure", "the special attack's success roll fails"),
    ),
    "TALENTS (entries of protagonist talents)": (
        ("on_use", "the player uses the talent (`talent` dict in scope: id, name, target_id, ...)"),
    ),
}

# `tw` API reference. Only members that exist in engine/scripting/context.py.
TW_API_REFERENCE = (
    "AVAILABLE `tw` API (use ONLY these members, scripts run in a sandbox):\n"
    "- tw.player: hp, mana, stamina, xp, name, role, tags, attributes, max_hp, status_effects | "
    "has_tag(tag), has_talent(id_or_name), damage(n), heal(n), modify_hp(delta), "
    "modify_mana(delta) -> int, modify_stamina(delta) -> int, modify_xp(delta), "
    "give_item(item_id, name=None, description=None), remove_item(item_id), has_item(item_id), "
    "add_status_effect(id_or_name, duration_ticks=None, tick_interval_ticks=None, stacks=1, source_id='script') -> bool, "
    "remove_status_effect(id_or_name) -> bool, cure_status_effect(id_or_name) -> bool, "
    "clear_status_effects(category=None, tag=None) -> int, has_status_effect(id_or_name) -> bool | "
    "inventory (list of item dicts), item_ids, equipment (dict of occupied slot -> item dict), "
    "equipped_ids, equipped(slot) -> item dict | None, has_equipped(item_id_or_name) -> bool, "
    "equipped_slot(item_id_or_name) -> str | None, take_item(item_id) (moves an existing item from "
    "wherever it is into the inventory), drop_item(item_id, scene_id=None), "
    "transfer_item(item_id, target_id) (to an NPC or a container in the scene)\n"
    "- tw.scene: id, npcs, items | teleport(scene_id) | teleport_dynamic(theme_or_zone_id, theme=None, *, zone_id=None, max_depth=3, danger_level='medium', max_npcs=None, audio_mode=None, cul_de_sac=True, instructions=None, instructions_scope=None, cluster_consistency=None, return_exit=True, label='Teleporter', fresh=False)\n"
    "- tw.exits.set_access(from_scene_id, to_scene_id, mode, text=None): overrules opening hours; "
    "mode 'open', 'closed' or 'auto' (back to the exit's own hours). Independent of the lock\n"
    "- tw.exits: is_locked(from_scene_id, to_scene_id), lock(from_scene_id, to_scene_id, reason), "
    "unlock(from_scene_id, to_scene_id)  (ALWAYS pass the two scene IDs of the exit)\n"
    "- tw.npcs / tw.objects (alias tw.items): get(id), exists(id), say(id, text), move(id, scene_id), "
    "move_to_player(id), kill(id), give_item(npc_id, item_id), drop_item(npc_id, item_id, scene_id=None), "
    "give_to_player(npc_id, item_id) (NPC hands an item it carries to the protagonist; None if it lacks it), "
    "attack(npc_id) (an NPC in the current scene starts turn-based combat after the turn), "
    "consume(npc_id, item_id) (the NPC uses a CONSUMABLE it carries: the item is destroyed and its "
    "HP/Mana/Stamina effects apply to the NPC; None if it lacks the item), "
    "say_directed(npc_id, direction, after=None, after_args=None) (the GM words the NPC's line in "
    "the next narration, e.g. say_directed('BRAM', 'sings a sailor song'); after='fn' runs that "
    "init_script function with after_args as keyword arguments once that narration is done)\n"
    "- tw.npcs persona (changes how the GM plays the NPC from then on, this session only): "
    "set_character(npc_id, text), set_goal(npc_id, text), add_trait(npc_id, trait), remove_trait(npc_id, trait)\n"
    "- tw.npcs memory (NPCs with memory_slots only; the same facts the GM keeps about the protagonist): "
    "remember(npc_id, key, text) (same key = update, '' = forget), recall(npc_id, key) -> str, "
    "recalls(npc_id, key) -> bool, forget(npc_id, key=None), memories(npc_id)\n"
    "- tw.npcs.get(npc_id) attitude towards the protagonist (rule mode rpg): .attitude (-2 hostile, -1 wary, "
    "0 neutral, 1 friendly, 2 devoted; usable in guards), .change_attitude(steps, reason='') (tells "
    "the player), .react(modifier=0, reason='') (rolls how the NPC takes it; the narration shows it)\n"
    "- tw.npcs.get(npc_id).routine (NPCs with a daily routine only): pause() (stays where it is), "
    "override(scene_id, until=None, activity='') (goes elsewhere; until '18:00' = next time the clock "
    "shows that, '2h' = from now, None = until the next routine window), resume() (back to the "
    "routine), .exists, .is_paused, .scene_id, .activity\n"
    "- tw.npcs combat allies: set_combat_group(npc_id, group) (NPCs sharing a group fight together; "
    "'' removes the group), set_assist_mode(npc_id, 'GROUP'|'ANYONE'|'NEVER') (when the NPC joins a "
    "fight it was not attacked in; '' = automatic)\n"
    "- tw.npcs.clone(npc_id, scene_id=None, hidden=None) -> NPC proxy or None: a fresh copy (full HP, "
    "empty inventory, same combat group) with a new ID, e.g. a pack from one pool NPC "
    "(is_template): for i in range(5): tw.npcs.clone('WOLF'). Max 20 clones per script run.\n"
    "- NPCs that come back: tw.npcs.spawn(npc_id, scene_id='current', position='', *, limit=0, "
    "cooldown=None) -> NPC proxy or None (fresh visible copy; limit = most living copies, cooldown "
    "'1d' = time since the last spawn), spawned(npc_id) -> living copies, despawn(npc_id) (out of the "
    "game), respawn(npc_id, scene_id=None, position='', *, after=None) (a defeated or despawned NPC "
    "returns with full HP; after='1d' counts from its defeat and the engine does the rest, so one "
    "call in on_defeat_script is enough), cancel_respawn(npc_id). NPC proxies also have despawn(), "
    "respawn(...), is_despawned, down_for\n"
    "- tw.npcs.hide(npc_id) / tw.npcs.reveal(npc_id): take an NPC out of the story (gone from its scene, "
    "no talk, fight or trade) or bring it back where it stands; combine with move(id, scene_id) to make "
    "it reappear elsewhere. NPC proxies also have hide() and reveal().\n"
    "- entity proxies from get(): id, name, current_scene_id, is_hidden, set_hidden(bool); NPCs also hp, mana, stamina, is_defeated, say(text), attack(), heal(n), damage(n), consume(item_id), "
    "character, goal (read/write), set_character(text), set_goal(text), add_trait(t), remove_trait(t), has_trait(t), "
    "combat_group, assist_mode, set_combat_group(group), set_assist_mode(mode), clone(scene_id=None, hidden=None); "
    "objects also state, switch_state, flip(), toggle(); NPCs and containers also items, item_ids, "
    "contains(item_id), put_item(item_id), take_item(item_id, to='player'|NPC id|container id); "
    "containers (CONTAINER/CONTAINER_SWITCH) also min_items, max_items, is_full, has_min_items; "
    "objects also clone(scene_id=None, hidden=None), destroy(), is_destroyed, hide(), reveal(), "
    "location(), move_to(target), give_to_player(), put_into(container_id), lock(), unlock(), is_locked\n"
    "- tw.objects.lock(item_id) / unlock(item_id) / is_locked(item_id): a locked CONTAINER or "
    "CONTAINER_SWITCH cannot be opened; any other locked item is TAKE-LOCKED (visible, cannot be "
    "picked up until unlocked; moving it to the player by script unlocks it)\n"
    "- quest items (item field quest_item: true) cannot be given to NPCs or companions by the "
    "player and the GM cannot remove them; scripts still move them, so a hand-in quest uses "
    "e.g. tw.player.transfer_item('LETTER', 'NPC_MAYOR') in the NPC's on_interact_script\n"
    "- item action guards (item field action_guards: [{action, expression, fail_message}], action "
    "in equip/unequip/use/pickup/drop/transfer) block player and GM actions while expression is "
    "false; scripts (tw.player.*, tw.objects.*) bypass guards\n"
    "- item tags (item field tags: ['food', 'stolen']): obj.tags, obj.has_tag(tag), "
    "tw.objects.by_tag(tag) / with_tag(tag), tw.player.items_with_tag(tag) / "
    "has_item_with_tag(tag), tw.inventory.with_tag(tag) / has_with_tag(tag)\n"
    "- item resources (item field resource: {label, max, current, cost_per_use, empty_message}, or "
    "{item_id, cost_per_use, empty_message} to use up the carried stack item item_id; "
    "hook on_depleted_script/_text): obj.resource, obj.resource_current / .charges, "
    "obj.resource_max, obj.resource_label, obj.is_empty, obj.set_resource(val), "
    "obj.spend(amount=None), obj.refill(amount=None), "
    "tw.objects.spend(id, amount=None), tw.objects.refill(id, amount=None), "
    "tw.objects.is_empty(id)\n"
    "- item stacks (item field stack: {quantity, max, places: [{at, quantity, hidden}]}; hooks "
    "on_stack_added / on_stack_removed / on_stack_empty _script/_text with item_id, quantity, "
    "old_quantity, change, amount in scope): tw.player.quantity(id), "
    "tw.objects.quantity(id, holder='player'), tw.objects.add_quantity(id, amount=1, to='player'), "
    "tw.objects.remove_quantity(id, amount=1, source='player') -> False when there are fewer, "
    "tw.objects.move_quantity(id, amount, to='player', source='player'); holder is 'player', an "
    "NPC, container or scene ID or 'current'. obj.quantity / obj.max_quantity / "
    "obj.set_quantity(n) read and set one pile\n"
    "- item operations on tw.objects (every item has exactly one holder: player, NPC, container "
    "or scene; moves take it from the old holder): clone(item_id, scene_id=None, hidden=None) -> "
    "proxy of a new copy with id <ITEM>_<n> for this game only (e.g. a dispenser: "
    "p = tw.objects.clone('POTION'); p.reveal(); p.give_to_player()), destroy(item_id), hide(item_id), "
    "reveal(item_id), location(item_id) -> {'type': 'player'|'npc'|'container'|'scene'|'destroyed', 'id': ...}, "
    "contents(holder_id) (items of a container or NPC; 'player' for the inventory), "
    "move_item(item_id, target) (target: 'player', NPC id, container id, scene id or 'current'), "
    "add_to_player(item_id), remove_from_player(item_id), add_to_scene(item_id, scene_id=None), "
    "put_in_container(item_id, container_id), take_from_container(container_id, item_id, to='player')\n"
    "- tw.switches: get(id), get_state(id, default), set_state(id, new_state, apply_outcomes=True), "
    "is_state(id, state), flip(id, apply_outcomes=True), toggle(id, apply_outcomes=True), "
    "enable_state(id, *states), disable_state(id, *states) (disabled states show a lock and cannot be "
    "clicked), is_state_enabled(id, state), is_state_disabled(id, state), disabled_states(id), "
    "get_status_text(id), set_status_text(id, text), clear_status_text(id) (hint shown in the switch "
    "panel) | switch proxies from get() or tw.switch(id): id, state, switch_state, states, "
    "initial_state, flip(), toggle(), disabled_states, enable_state(*states), disable_state(*states), "
    "set_state_enabled(state, enabled), is_state_enabled(state), status_text (read/write), "
    "set_status_text(text), clear_status_text(). All of this also works on CONTAINER_SWITCH items and any non-CONSTRUCTABLE item with switch states.\n"
    "- tw.vars: get(key, default), set(key, value)  (persistent story flags)\n"
    "- tw.story: narrate(text), narrate_raw(text), direct(text, after=None, after_args=None)  (soft hint for the GM's next narration; after='fn' runs that init_script function once it is done), skip_narration() (no GM narration next pass, e.g. while audio plays), system_message(text), reject_action(reason)\n"
    "- tw.memories.add(description, scope='global'|'local', emotion='positive'|'negative'|'neutral', npc_id=None)\n"
    "- tw.quests: complete(quest_id), fail(quest_id), is_completed(quest_id)\n"
    "- tw.awards.grant(award_key) | tw.dice.d20()\n"
    "- tw.checks.roll(stat, difficulty, reason=''): visible dice check of the protagonist (rpg mode), "
    "stat strength/dexterity/intelligence/wisdom/charisma, difficulty easy/medium/hard/very_hard; "
    "returns {'success', 'partial', 'critical', 'fumble'}\n"
    "- tw.sequences (alias tw.sequence; only ONE sequence is active at a time): start(seq_id), "
    "end(seq_id=None, advance=None) / complete(seq_id=None, advance=None) / complete_current(advance=None) "
    "(advance defaults to True in 'linear' and False in 'dynamic' progression mode), advance(), "
    "clear() (no active sequence, completes nothing), "
    "is_active(seq_id), is_completed(seq_id), get_active() -> dict|None, get_active_id(), all(), "
    "progression_mode, active_id, tw.sequence.id, tw.sequence.title\n"
    "- tw.llm.ask(prompt, model='simple'|'advanced', system='') -> str: asks the LLM for a short "
    "text (max 3 calls per trigger, returns '' on failure, not usable in guards). Use sparingly for "
    "flavour text and always provide a fallback: tw.llm.ask(...) or 'fixed text'.\n"
    "- tw.llm.ask_json(prompt, schema=None, model='simple'|'advanced', system='') -> dict|list|None: "
    "asks the LLM for JSON, repairs fences/formatting, and validates against `schema` (e.g. "
    "{'question': 'str', 'options': {'type': 'list', 'items': 'str', 'min_len': 4, 'max_len': 4}, "
    "'correct_index': {'type': 'int', 'min': 0, 'max': 3}}). Returns None on error or invalid JSON.\n"
    "- tw.json: loads(text, schema=None, default=None), dumps(value) -> str, validate(data, schema) -> bool\n"
    "- tw.game (alias tw.session): time | win(reason) / game_won(reason), game_over(reason). "
    "Respawn mode: respawn_point (scene id or None), respawns (count), "
    "set_respawn_point(scene_id); on_respawn scripts run after a revival. "
    "Fast travel: fast_travel_points (unlocked scene ids), fast_travel_enabled, "
    "unlock_fast_travel(scene_id) / lock_fast_travel(scene_id) for scenes marked as fast travel "
    "points, set_fast_travel(enabled, reason=None) to forbid fast travel for a while. "
    "Completing the last sequence does NOT win the adventure; use completed_guard_expression or tw.game.win()\n"
    "- tw.time: elapsed_ticks (alias now), turn_count (deprecated alias ticks), day, hour, minute, "
    "format(), format_ticks(t), format_duration(t), to_units(t) | set(t), advance(t), rewind(t), "
    "pause(), resume(), set_ticks_per_turn(t), allow_gm_time(bool) | at(t, handler), after(t, handler), "
    "every(t, handler), cancel(timer_id). t is ticks or text like '2h 30m', '5t', '2u'; the clock advances "
    "after every narrated player message; handlers live in init_script and receive time_event.\n"
    "- tw.audio (experimental, only when the server has audio generation on): "
    "generate(prompt, name=None, duration=None, play=True, loop=True) -> track id, "
    "play(name or audio library track id, volume=1.0), stop() (silences scene audio too), "
    "release() (back to the scene's own audio), stop_speech(fade=0.5) (fades out the TTS and holds it until the next action), "
    "set_volume(0..1), has(name), current, is_playing. The prompt describes "
    "the audio (genre, instruments, mood, tempo), e.g. 'slow dark ambient, low strings, dripping "
    "water'. Rendering takes seconds to minutes and runs in the background; the old audio keeps "
    "playing meanwhile. Always pass a name for audio that repeats (scene themes, battle music): "
    "calling generate again with the same name replays the stored track instead of rendering a "
    "new one. Typical place: on_enter_scene or on_start_sequence.\n"
    "- tw.party (companions): recruit(npc, tactics=None) (joins and becomes the active "
    "companion that follows the protagonist through scene changes; recruit it in the "
    "player's scene), dismiss(npc=None), wait(), follow(), set_active(npc), "
    "set_tactics(tactics, npc=None) | active (id or None), companion (NPC proxy), members, "
    "following, is_member(npc), is_active(npc), tactics_of(npc=None). tactics: BALANCED, "
    "OFFENSIVE, DEFENSIVE, SUPPORT. Typical place: the on_choice handler of a recruitment "
    "dialog.\n"
    "- tw.dialog.choose(prompt, options, on_choice, speaker=None, narrate=False): shows the player a "
    "multiple-choice dialog (NPC conversation, riddle, dilemma). `options` is a list of labels or "
    "{'label': ..., 'visible_if': '<guard expression>'} dicts (max 8). The call does NOT wait: once "
    "the player picks, the engine calls the function named by `on_choice` with the chosen option's "
    "index (its position in `options`). That handler MUST be defined in the top-level `init_script` or in a scene's "
    "or sequence's `helpers_script`; "
    "it may call tw.dialog.choose again for multi-step conversations. Set `speaker` to the NPC's name "
    "when a character asks: the prompt is then spoken by that NPC and the options by the protagonist. "
    "Leave it out for devices and dilemmas. narrate=True lets the GM narrate the outcome. "
    "In rpg mode a risky option may carry a dice check: {'label': ..., 'check': {'stat': 'charisma', "
    "'difficulty': 'medium'}}; the handler reads dialog_choice['check']['success']. Use checks "
    "sparingly, only where failing leads somewhere interesting, always next to an option without a "
    "check, and never as the only way forward.\n"
    "- tw.cutscene.play(cutscene_id): shows a cut-scene of `cutscenes` (narrated slide show) over "
    "the screen once the script is done; it does not wait. Chapters show theirs by "
    "`start_cutscene_id`; use play() for other moments (a reveal, a death, the ending). Add "
    "tw.story.skip_narration() when the cut-scene replaces the narration.\n"
    "- tw.dialog.tree(tree, on_end=None, on_action=None, speaker=None, start_node=None): RPG-style "
    "nested NPC conversation. tree = {'npc_id': ..., 'initial_node': 'root', 'nodes': {node_id: "
    "{'npc_text': ..., 'responses': [{'text': ..., 'next_node': node_id or None (ends), "
    "'condition': '<guard expression>', 'once': True, 'script': '<tw code>', 'action': 'NAME'}]}}} "
    "(max 100 nodes, 8 responses each). on_action(action, dialog_choice) runs for responses with "
    "an 'action'; a response may carry 'check' as above, a failure then leads to its 'fail_node'; "
    "on_end(path) gets the visited steps [{node, response, text, action}]. The tree "
    "dict and both handlers MUST be defined in `init_script` or a scene's/sequence's `helpers_script`.\n"
    "- tw.save(label=''): creates a save state the player can return to (e.g. right before an "
    "irreversible decision); shows 'Game saved: <label>'.\n"
    "- tw.log / tw.debug: tw.log(msg), tw.log.info/warn/error(msg) or print(msg) (outputs to server console); "
    "tw.debug(msg) (emits in-game [DEBUG: Script] notification when debug mode is ON)\n"
)

_EXAMPLES = (
    "VALID EXAMPLES:\n"
    "1. Trap on interact (top-level: trigger='on_interact', target_id='CHEST_01'):\n"
    "   if not tw.vars.get('trap_disarmed', False):\\n"
    "       tw.player.damage(15)\\n"
    "       tw.story.narrate('A poisoned needle springs from the lock mechanism! (-15 HP)')\n"
    "2. Gatekeeper on enter scene (top-level: trigger='on_enter_scene', target_id='SCENE_GATES'):\n"
    "   if not tw.player.has_item('ITEM_KEY'):\\n"
    "       tw.exits.lock('SCENE_GATES', 'SCENE_COURTYARD', 'The heavy iron portcullis is barred.')\\n"
    "       tw.story.narrate('The sentinel lowers his spear, barring the passage.')\\n"
    "   else:\\n"
    "       tw.exits.unlock('SCENE_GATES', 'SCENE_COURTYARD')\n"
    "3. Cursed weapon (inline on the object: on_equip_script):\n"
    "   tw.player.damage(5)\\n"
    "   tw.story.narrate('The blade burns your palm as you grip it.')\n"
    "4. Boss loot (inline on the NPC: on_defeat_script):\n"
    "   tw.player.give_item('ITEM_BOSS_KEY')\\n"
    "   tw.story.narrate('The warlord drops a heavy iron key.')\n"
    "5. Atmosphere only (inline `..._text` field, no code): on_enter_scene_text = "
    "'A cold draft carries the smell of old blood.'\n"
    "6. Switch activation (inline on switch: on_success_script):\n"
    "   tw.exits.unlock('SCENE_LAB', 'SCENE_VAULT')\n"
    "   tw.story.narrate('A loud click echoes through the vault corridors.')\n"
    "7. Secret document on read (inline on READABLE object: on_read_script):\n"
    "   tw.vars.set('read_secret_plans', True)\n"
    "   tw.story.narrate('You memorize the classified blueprints.')\n"
    "8. Container unlock guard (inline on CONTAINER object: unlock_expression & on_unlock_success_script):\n"
    "   unlock_expression = \"tw.switches.get('POWER_CORE') == 'ACTIVE'\"\n"
    "   on_unlock_success_script = \"tw.story.narrate('The cryo-chamber decompresses with a hiss.')\"\n"
    "9. Exit unlock guard and traversal (inline on exit: unlock_expression, on_unlock_success_script, on_exit_used_script):\n"
    "   unlock_expression = \"tw.switches.get('DRAWBRIDGE_LEVER') == 'LOWERED'\"\n"
    "   on_unlock_success_script = \"tw.story.narrate('The heavy portcullis raises.')\"\n"
    "   on_exit_used_script = \"tw.vars.set('entered_keep', True)\"\n"
    "10. Quest deterministic guard (inline on quest: guard_expression):\n"
    "   guard_expression = \"tw.player.has_item('ANCIENT_RELIC') and tw.vars.get('relic_cleansed') == True\"\n"
    "11. Award deterministic guard (inline on award: guard_expression):\n"
    "   guard_expression = \"tw.vars.get('pacifist_boss_spared') == True\"\n"
    "12. Adventure Win deterministic guard (top-level completed_guard_expression):\n"
    "   completed_guard_expression = \"tw.vars.get('boss_defeated') == True and tw.player.has_item('ITEM_CRYSTAL')\"\n"
    "13. Adventure Loss deterministic guard (top-level gameover_guard_expression):\n"
    "   gameover_guard_expression = \"tw.vars.get('countdown', 10) <= 0 or tw.vars.get('alarm_tripped') == True\"\n"
    "14. Guard attacks once the idol is taken (top-level: trigger='on_turn_end', target_id=None):\n"
    "   if tw.player.has_item('ITEM_IDOL') and not tw.vars.get('idol_alarm', False):\\n"
    "       tw.vars.set('idol_alarm', True)\\n"
    "       tw.npcs.attack('NPC_TEMPLE_GUARD')\n"
    "15. Special attack success hook (inline on a special_actions entry: on_success_script):\n"
    "   if special['crit']:\\n"
    "       tw.story.narrate('The insult is so brutal that the troll starts to cry.')\n"
    "16. Special attack unlock guard (protagonist special_actions entry with is_locked=true):\n"
    "   unlock_guard_expression = \"tw.vars.get('trained_with_master') == True\"\n"
    "17. NPC hands over an item once convinced (inline on NPC BRENDA: on_receive_item_script):\n"
    "   if 'LOVE_LETTER' in received_item_ids and tw.npcs.give_to_player('BRENDA', 'BRENDA_KEY'):\\n"
    "       tw.npcs.say('BRENDA', 'Fine, charmer. Take it before I change my mind.')\n"
    "18. Bomb choice dialog (handler in top-level init_script, dialog opened by the bomb's "
    "on_pickup_script):\n"
    "   init_script:\n"
    "   def on_bomb_wire(answ):\\n"
    "       if answ == 0:\\n"
    "           tw.vars.set('bomb_disarmed', True)\\n"
    "           tw.story.narrate('The ticking stops. You disarmed the trap.')\\n"
    "       elif answ == 1:\\n"
    "           tw.game.game_over('The bomb exploded.')\\n"
    "       else:\\n"
    "           tw.player.damage(5)\\n"
    "           tw.story.narrate('Panic costs you precious seconds.')\n"
    "   on_pickup_script:\n"
    "   tw.dialog.choose('The bomb starts ticking. What do you do?', "
    "['Cut the red wire', 'Cut the blue wire', 'Scream like a baby'], on_choice='on_bomb_wire')\n"
    "19. Riddle conversation opened by talking to the NPC (inline on NPC SPHINX: "
    "on_interact_script):\n"
    "   tw.dialog.choose('What walks on four legs at dawn, two at noon, three at dusk?', "
    "['A man', 'A dog', 'A ghost'], on_choice='on_sphinx_riddle', speaker='The Sphinx', "
    "narrate=True)\n"
    "   (init_script defines on_sphinx_riddle(answ) and unlocks the gate exit when answ == 0)\n"
    "20. Microwave (CONTAINER_SWITCH, max_items=1, switch_states ['OFF','COOK'], "
    "switch_disabled_states ['COOK'], switch_status_text 'Put something inside first.'):\n"
    "   on_items_added_script:\n"
    "   m = tw.switch('MICROWAVE')\\n"
    "   m.enable_state('COOK')\\n"
    "   m.clear_status_text()\n"
    "   on_items_removed_script:\n"
    "   m = tw.switch('MICROWAVE')\\n"
    "   m.disable_state('COOK')\\n"
    "   m.set_status_text('Put something inside first.')\n"
    "21. Hub chapter (sequence_progression_mode='dynamic'; a scene's on_enter_scene_script):\n"
    "   if not tw.sequences.is_completed('SEQ_ARCHIVE') and not tw.sequences.is_active('SEQ_ARCHIVE'):\\n"
    "       tw.sequences.start('SEQ_ARCHIVE')\n"
    "   (simpler: give SEQ_ARCHIVE activation_scene_id='ARCHIVE'; end it with tw.sequences.end())\n"
    "   Only after another chapter: activation_guard_expression=tw.sequences.is_completed('SEQ_INTRO')\n"
)


def _top_level_trigger_lines() -> str:
    return "".join(
        f"  - `{name}`: {when}; `target_id` = {target}\n"
        for name, when, target in TOP_LEVEL_TRIGGERS
    )


def _inline_trigger_lines() -> str:
    lines = []
    for kind, triggers in INLINE_TRIGGERS.items():
        fields = ", ".join(f"`{base}_script`, `{base}_text`" for base, _ in triggers)
        whens = "; ".join(f"{base}: {desc}" for base, desc in triggers)
        lines.append(f"- {kind}: {fields}  ({whens})\n")
    return "".join(lines)


def build_decision_rules(scripts_generation_enabled: bool) -> str:
    """Hard rules before soft rules: whatever decides progress is checked by code, not the GM."""
    if scripts_generation_enabled:
        social = (
            "- SOCIAL SOLUTIONS (persuading, bribing, confronting): use tw.dialog.choose or "
            "tw.dialog.tree opened by the NPC's on_interact_script, or on_receive_item_script for a "
            "handed-over item. Let the script set a flag or unlock the way, and let the guard read "
            "it. Every flag a guard reads must be set by some script.\n"
        )
    else:
        social = (
            "- Event scripts are off, so no flag or variable is ever set: guards may only read "
            "items, scenes, defeated NPCs and switch states.\n"
        )
    return (
        "\n\nDECISION RULES (HARD RULES BEFORE SOFT RULES):\n"
        "Always prefer deterministic hard rules, checked by code, over conditions the Game Master "
        "has to judge. The Game Master may miss a judged condition or accept it by mistake.\n"
        "- EVERY sequence, quest and award needs a hard rule (`required_item_id`, "
        "`required_scene_id`, `required_defeated_npc_id`) or a `guard_expression`. It must not "
        "already be true when its chapter begins.\n"
        "- WIN AND LOSS: always set `completed_guard_expression` and `gameover_guard_expression`. "
        "The win guard becomes true only at the very end of the story. If only the protagonist's "
        "death loses the game, use `tw.player.hp <= 0`; when 0 HP means respawn, use a story flag "
        "instead.\n"
        "- LOCKED exits and containers: use `code_to_unlock`, `item_to_unlock` or "
        "`unlock_expression`; avoid `rule_to_unlock`.\n"
        f"{social}"
        "- Texts such as `end_condition`, a quest's goal, an award's `requirement`, "
        "`completed_condition` and `gameover_condition` only describe what the hard rule checks.\n"
        "- Values the user's blueprint fixes always win over these rules.\n"
    )


def build_scripts_requirement(scripts_generation_enabled: bool) -> str:
    """Return the scripting section appended to the world generation user prompt."""
    if not scripts_generation_enabled:
        return (
            "\nSCRIPTING: Do NOT generate any custom scripts. Keep scripts: [], init_script and "
            "every scene's and sequence's helpers_script empty, "
            "every sequence's soft_rules: [] and do not populate any on_*_script or on_*_text "
            "fields (leave them as empty strings). Do not use tw.dialog."
        )
    separator = "=" * 80
    return (
        f"\n\n{separator}\n"
        "CRITICAL DIRECTIVE - EVENT SCRIPTS ACTIVELY REQUESTED BY USER:\n"
        "The user has explicitly turned ON the Event Scripts Engine for this adventure. "
        "The world MUST contain interactive event scripts!\n\n"
        "1) TOP-LEVEL SCRIPTS: generate between 1 and 3 high-quality, deterministic scripts in the "
        "top-level `scripts` array. Each has `id` (unique uppercase slug, e.g. 'SCRIPT_TRAP_CHEST'), "
        "`name`, `trigger`, `target_id`, `code` and optional `description`. "
        "`trigger` must be EXACTLY one of:\n"
        f"{_top_level_trigger_lines()}\n"
        "2) INLINE TRIGGERS: you MUST ALSO attach inline triggers directly to entities. Every trigger has a "
        "`..._text` field (prints a fixed message) and a `..._script` field (runs `tw` code). "
        "Use an empty string for every trigger you do not need. Fill the following fields where they fit "
        "the story (aim for several across different entity kinds, e.g. a cursed item, a guarded scene, "
        "a boss that drops loot):\n"
        f"{_inline_trigger_lines()}\n"
        "3) SEQUENCE SOFT RULES: every sequence has a `soft_rules` list of narrative rules that are "
        "ONLY active while that sequence runs. Each entry has `id` (unique uppercase slug), "
        "`condition` (a concrete, observable player action judged by the GM, e.g. 'The player bribes "
        "the guard'), `script` (tw code the engine runs when the GM reports the condition as "
        "fulfilled), optional `text`, optional `guard_expression` (deterministic precondition) and "
        "optional `max_triggers` (use 1 for one-off rewards). Soft rules are a LAST RESORT (see "
        "DECISION RULES): use [] unless no hook, dialog or guard can express the player's action, "
        "or the user's blueprint defines the rule. Always set `guard_expression` and "
        "`max_triggers`, never make a soft rule the only way forward, and describe the action in "
        "the condition, not its outcome (the GM never sees the script).\n\n"
        "4) CHOICE DIALOGS: use tw.dialog.choose (see API below) for NPC conversations, riddles and "
        "dilemmas where the player picks from fixed answers. Open the dialog from a script, "
        "e.g. the NPC's on_interact_script, and define its `on_choice` handler function in the top-level `init_script` "
        "or in the `helpers_script` of the scene or sequence the dialog belongs to. "
        "Every branch must keep the adventure winnable: a wrong answer may cost HP or reopen the "
        "dialog, but must not block the main path unless it is an intended game over.\n\n"
        "5) SEQUENCE SCRIPTS: every sequence has a `scripts` list with the same shape as top-level "
        "scripts (`id`, `name`, `trigger`, `target_id`, `code`) that ONLY run while that sequence "
        "is active (any top-level trigger except on_init). Prefer them over top-level scripts for "
        "chapter-specific behaviour, e.g. an on_interact script on an object that should only "
        "react during one chapter. Use [] for sequences without such scripts.\n\n"
        "6) HELPER BLOCKS (SCENES AND SEQUENCES): every scene and every sequence has a "
        "`helpers_script` field for functions and constants that belong to that place or chapter "
        "(a scene's puzzle logic, a chapter's dialog handlers or scoring rules). Pick the home "
        "that matches the logic: a lever puzzle belongs to its scene, an interrogation that "
        "spans several rooms belongs to its sequence, and helpers used everywhere stay in "
        "`init_script`. All blocks work like the definitions in `init_script`: ONLY `def` "
        "statements and constant assignments (NAME = number/string/list/dict) are loaded, on "
        "every script run, and every script can call them wherever the player is and whichever "
        "chapter is active (load order: init_script, sequences by order, scenes). Any other "
        "statement there NEVER runs, so put set-up code into `init_script`, "
        "`on_enter_scene_script` or `on_start_sequence_script`. Prefix helper names with their "
        "scene or chapter (e.g. crypt_open_lid, trial_score_answer) so they never clash. Use an "
        "empty string for scenes and sequences without helpers.\n\n"
        "RULES:\n"
        "- Only reference scene/exit/NPC/object/quest IDs that exist in this manifest.\n"
        "- Prefer `..._text` for pure flavour, `..._script` for mechanics (damage, items, locks, flags).\n"
        "- Keep inline scripts short (max ~10 lines); never use imports, file/network access or loops over huge ranges.\n"
        "- `on_equip_*`/`on_unequip_*` are only meaningful for WEAPON/WEARABLE objects.\n"
        "- Scripts must be consistent with the walkthrough: they must never make the adventure unwinnable.\n\n"
        f"{TW_API_REFERENCE}\n"
        f"{_EXAMPLES}"
        f"{separator}\n"
    )
