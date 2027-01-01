# In-Game Debugging Guide

TaleWeaver provides a suite of administrative commands to help developers and testers inspect and manipulate the game state directly from the chat interface.

## Activation

There are two ways to turn debug mode on:

- **Permanently (global):** set the following environment variable in your `.env` file and restart the backend:

  ```env
  TALEWEAVER_DEBUG_ENABLED=True
  ```

  Debug mode is then on for every session, including new ones, and `/debug off` cannot turn it off.

- **Per session:** with `TALEWEAVER_DEBUG_ENABLED=False`, type `/debug on` in a session to enable debug mode for that session only (`/debug off` disables it again).

While debug mode is off, every other `/debug` command is treated as an unknown command.

## Command Syntax

All debug commands are prefixed with `/debug`.

| Command | Description |
|---------|-------------|
| `/debug engine` | Shows server diagnostics (Version, OS, Session ID, etc.). |
| `/debug scenes` | Lists all scenes in the current adventure with their IDs. |
| `/debug npcs` | Lists all NPCs with IDs and their current location. |
| `/debug items` | Lists all items (inventory and world) with IDs. |
| `/debug exits` | Lists all exits, their destinations, and lock status. |
| `/debug walkthrough` | Unlocks the current chapter's walkthrough for free for the Play-Agent (players buy a detailed hint from Buzz, `/hint`, 250 XP) and shows all sequence walkthroughs in chat. |
| `/debug game_won` | Forces the session into a "Won" state. |
| `/debug game_over` | Forces the session into a "Lost" state. |
| `/debug quest_finished` | Completes the currently active quest. |
| `/debug claim_awards` | Grants all possible awards in the adventure. |
| `/debug exp [amount]` | Grants the specified amount of XP to the avatar. |
| `/debug kill [NPC_NAME\|ID]` | Removes an NPC from the world. |
| `/debug delete_item [ITEM_KEY\|ID]` | Removes an item from the world or inventory. |
| `/debug open_exit [EXIT_ID]` | Unlocks a specific exit for this session (route override, session exit row and map edge, like `tw.exits.unlock`). No unlock hooks fire. |
| `/debug goto [SCENE_ID]` | Teleports the hero into the scene, ignoring exits and locks. The scene's `on_enter_scene` script/text fires as on a normal arrival, but there is no arrival narration. |
| `/debug szene` | Shows technical details of the current scene. |
| `/debug map` | Shows summary counts of world elements. |
| `/debug log on/off` | Toggles detailed engine logging in the console. |
| `/debug time` | Shows the in-game clock: time, ticks, pause state, minutes per tick, whether the GM may change time, active timers and `on_time_reached` scripts (armed/fired). |
| `/debug time set T` / `add T` / `sub T` | Sets the elapsed in-game time or moves it forward/back. `T` is minutes or text like `2h 30m`, `1d`, `1:30`. Due time events fire right away. |
| `/debug time tick [N]` | Simulates N narration ticks (default 1, max 100); respects the pause and the minutes per tick. |
| `/debug time pause` / `resume` | Pauses or resumes the narration ticks (GM time changes are ignored while paused). |
| `/debug time pace T` / `pace reset` | Overrides the minutes per tick for this session / goes back to the adventure's pacing. |
| `/debug time gm on` / `off` / `reset` | Overrides whether the GM may change the time / goes back to the editor setting. |
| `/debug time cancel TIMER_ID` | Cancels a `tw.time` timer. |
| `/debug dice N` | Sets the d20 of the next [dice check](specs/dice_checks.md) (1 to 20): free text, dialog answer or `tw.checks.roll`. Used once. |

### Running Script Code: `/script <code>`

`/script` runs statements of the [scripting API](scripting_engine.md) (`tw.*`) in the current session. It works only while debug mode is on (`/debug on`, or `TALEWEAVER_DEBUG_ENABLED`); otherwise it is an unknown command. The code runs in the same sandbox as event scripts and its changes are applied for real (items move, variables change, NPCs speak), so it is a quick way to try a script line before putting it into the editor.

- A single expression answers with its value: `/script tw.npcs.get('BRAM').hp` → `= 40`.
- Several statements are separated with `;`: `/script tw.player.heal(10); tw.vars.set('door', 'open')`.
- The answer is one debug message: `[DEBUG SCRIPT] OK` (or `FAILED`), the code after `>>>`, then the value (`= ...`) or the syntax and script errors. Script output such as `tw.story.narrate(...)` or NPC lines appears as usual.
- Unlike `/debug`, the code is passed on exactly as typed, so IDs and strings keep their case.

## Practical Examples

### 1. Unlocking the Walkthrough
If you want to check the adventure's solution without spending XP:
`user: /debug walkthrough`

### 2. Resolving Entity Conflicts
If an NPC is blocking a path and you want to remove it:
`user: /debug kill Grog the Gatekeeper`

### 3. Finding an Exit ID
If you need to force open a door but don't know the ID:
`user: /debug exits`
(Then use the ID found)
`user: /debug open_exit exit_42`

### 4. Using the Debug World Map
The **World Map** tab of the debug inspector (bug icon) shows every scene, unmasked by fog-of-war:
- **Click a scene** to teleport there (`/debug goto`). Clicking the current scene only opens its details; dragging the map does not count as a click.
- **Click the red lock badge** on a locked passage to unlock it (`/debug open_exit`).
The inspector reloads its data after each action.

### Inspecting NPCs
The **NPCs** tab of the debug inspector lists every character as a compact tile: portrait, name, ID, alive or defeated, hidden marker, current scene and HP. "Here" marks characters in the protagonist's scene. The search field and the filters (current scene, alive, hidden) narrow the list.

**Click a tile** to open the character's details: HP, stamina, mana and attributes, the persona (character, goal, description) and GM notes, movement and allowed scenes, the inventory, the `.twe` export, and the actions *Heal*, *Kill* and *Unhide*. Esc or a click outside closes the details; the inspector stays open. The details also show what the engine keeps for [NPC memory](world-builder-syntax.md#npc-memory) and [NPC conversations](world-builder-syntax.md#npc-conversations):
- **NPC Memory**: every stored fact as `key: text` and the used / available slots. Facts picked up by gossip are marked `gossip` (their text starts with "Heard from ...").
- **Gossip**: which facts the character heard from whom, and whom it told what.
- **Conversations**: the relations as the game sees them now (`[script]` marks a change by `tw.npcs.set_relation`), "No chatter" for `chatty: no`, and each conversation topic with its partner, clue, guard and whether it is `heard` or still `open`.

A bar above the tiles shows the session-wide state: the adventure's chatter level, the player's chatter switch, gossip, the quiet messages counted in the current scene, the last pair that talked, the heard topic ids, a conversation direction still waiting for the next narration (`pending`) and the **gossip log** (newest first: who told whom what, where and at which minute). When gossip is off, the bar says so: a session keeps the adventure settings it started with, so switching gossip on in the editor only affects new sessions.

### Downloading Images and Entities
- **Images ZIP** (inspector header) downloads every image of the session in one archive: scenes (template and dynamically generated), NPCs and items (including dynamic spawns) and the protagonist portrait, sorted into `scenes/`, `npcs/`, `items/` and `protagonist/`. Only real image files are packed (PNG, JPEG, WebP, GIF, checked by content); remote URLs, missing files and anything that is not an image are listed in `missing.txt`.
- The **download icon** next to an NPC's or item's ID exports that entity with its current session values and image as a `.twe` bundle, the same format as the editor's *Export (.twe)*, so it can be imported into any adventure (editor: *Import NPC* / *Import Item*).

Both need debug mode and only work for your own session (`GET /adventures/{game_id}/session-debug/images.zip`, `GET /adventures/{game_id}/session-debug/export/{entity_id}`).

### 5. Checking a Script Value
To see whether a variable was set and how many HP an NPC has left:
`user: /script tw.vars.get('alarm')`
`user: /script tw.npcs.get('TEMPLE_GUARD').hp`

### 5. Testing Reward UI
To see how the game looks when won:
`user: /debug game_won`
