# Updating Running Sessions to a New Adventure Version

Status: planned. U0 (complete exit copies) is done (PR #406); stages U1 to U4 are open, see
[Stages](#stages).

A session owns a full copy of the world plus the frozen adventure snapshot
(`entity_states["__manifest_snapshot__"]`). Updating an adventure never changes it, except for
regions built later (`engine/sessions/session_expansion.py`, additive only). This feature lets a
player bring a running session to the installed version and keep the progress.

## Findings

* The session card shows the version of the installed adventure, not the one the session started
  with. Nobody can see that a session is old.
* In the history of `taleweaver-adventures`, 13 of 31 version changes added content, 10 changed the
  init script, and 4 removed content (all in the Test-Lab). The world also changed 6 times without a
  new version number, so the number alone does not tell whether a session is current.

## Decisions

| Question | Decision |
| --- | --- |
| When is an update offered? | Only as an entry in the session card's context menu. The game never asks, also not at start, and never updates by itself. |
| How is the player warned? | With a prominent warning about stability and the other risks. The update starts only after ticking "I understand the risks". |
| What happens to removed items and NPCs? | They are removed, also from the inventory, the equipment and the party. Keeping them would ruin the balancing of the new version. |
| What if the active chapter is gone? | The update is blocked unless the author names a successor chapter. |
| Is there a way back? | Yes. A save state is written before the update, and "Undo update" loads it. |
| Can one tell that a session was updated? | Yes. The session carries a flag that an update was carried out. |

The rule for removed items and NPCs is applied to scenes and open quests too. This is an
assumption, not an explicit decision.

## The basic rule

What the author writes comes from the new version. What the player experienced stays. What the new
version no longer has is removed.

Three states are compared: the version the session started with (**base**), the installed version
(**new**) and the **session** itself.

| Kind | Examples | Rule |
| --- | --- | --- |
| Author content | Descriptions, images, music, scripts, chapter goals, GM rules | New version |
| Play state | Location, inventory, HP, opened doors, finished quests, memories, attitudes | Stays, as long as the NPC, item or quest still exists |
| Start values | An NPC's start scene, a lock, a switch position, an enemy's stats | New version only if the session value still equals the base |
| Added content | Scenes, NPCs, items, quests, chapters | Added |
| Removed content | A deleted scene, NPC, item or open quest | Removed |

## Cases

* **The player stands in a removed scene.** The scene stays with its outgoing exits until the player
  leaves, then no way leads back. Other removed scenes disappear at once, also visited ones.
* **A carried item was removed.** It goes, even when equipped. If it opened a lock, the new lock
  applies. Doors that are already open stay open.
* **A removed NPC is a companion or carries something.** It leaves the party and disappears with its
  memories. Items that still exist are not lost: what the player gave it, or put into a removed
  container, goes to the player's inventory. Everything else lies where the new version puts it.
* **An open quest was removed.** It leaves the quest log. Finished quests and earned EXP stay.
* **The active chapter is gone.** Blocked, unless the changelog names a successor.
* **A new chapter lies before the current one.** It counts as skipped. Finished chapters stay
  finished, and their scripts do not run again.
* **The init script changed.** Its functions apply at once. Its start part must not run again, because
  that would reset progress. A dry run of the old and the new script finds new variables, and only
  missing ones are added. Anything else is up to the author's `on_adventure_update` script.
* **The hero has new start values or equipment.** The hero stays unchanged. The author can hand out
  extras in `on_adventure_update`.
* **The story so far contradicts the new world.** The chat history stays. The narrator gets a one-time
  reminder that the current world state takes precedence. Small breaks remain possible.
* **Older save states** hold the old world and the old snapshot. Loading one returns the session to
  the old version, and the menu entry appears again.

## Player flow

1. The session card's menu (`SessionCardMenu.vue`) shows "Update adventure 1.1.1 → 1.2.0" when the
   installed content differs. With the same version number it reads "Update adventure (content
   changed)", which is the usual case for own adventures after an editor save.
2. A dialog opens with the warning. Below it are the author's changelog and the effects on this
   session, without giving away new places or characters.
3. The check has one of three results: fits, fits with notes, or not possible (keep playing the old
   version or start over).
4. After "I understand the risks" is ticked, the update can start. It saves first, applies everything
   in one transaction and adds a line to the chat history. After an error the old state is intact.
5. "Undo update" loads the save state from before. The dialog says that later turns are lost.

The warning names the risks:

* The update can make the session unstable. Scripts, puzzles or quests may get stuck.
* Items and companions that the new version no longer has are lost. The affected ones from the
  inventory and the party are listed by name.
* The story may contradict what happened so far.
* In the worst case the adventure can no longer be finished with this session.
* Without the update the session keeps working as it is. That is the safe choice.

The update is blocked during a turn, in combat, while a choice is open and during a cut-scene.
Finished sessions get no menu entry. The dialog must work on a phone.

## Technical design

* **Base state:** a new table `adventure_revisions` stores each adventure state once, keyed by a hash
  over its content. A session only keeps the hash. The Test-Lab manifest is 559 KB, too much for
  another copy per session and save state.
* **Detection:** a session is old when its hash differs from the installed adventure's.
* **Comparison:** reuse `engine/adventures/template_state.py` and `json_changes.py`. Exits are matched
  by source and target scene, because their ids change with many exports.
* **Plan and apply:** `engine/sessions/session_update.py` builds a plan first. Preview and execution
  use the same plan.
* **Save state:** a new checkpoint type `ADVENTURE_UPDATE`, exempt from the limits of 5 automatic
  checkpoints and 10 saves. It must also cover fields that save states miss today, such as the image
  style and voice direction.
* **Update flag:** `entity_states["__adventure_updates__"]` lists every update carried out: old and new
  version, both hashes and the time. A session with at least one entry counts as updated. The record
  is written in the same transaction as the update. Clones and session exports keep it, and since it
  is part of every save state, "Undo update" takes it back. The session card shows it as "Updated from
  1.1.1", and `scripts/inspect_state.py show-session` prints it, so a bug report tells whether the
  session was updated.
* **Images:** new ones go into the session's folder. Old ones stay while a save state needs them.
* **Map:** visited places stay visible. Names and images are refreshed.
* **Manifest:** a new field `changelog`, per version with `text`, an optional successor chapter and
  a "restart needed" flag.
* **Ownership:** every endpoint resolves the session with `user_id` and joins the parametrized list in
  `tests/test_session_ownership.py`.

Sessions started before U1 have no stored base. The snapshot in their own copy serves as a
substitute. Where it is incomplete, for example after editor changes, a start value is left as it is
in the session.

## Stages

| Stage | Content | Effort |
| --- | --- | --- |
| U0 | Copy exits completely (guards, scripts, texts). Done in PR #406, for newly started and imported sessions only. | S |
| U1 | Store the base state, detect old sessions, show the session's real version | M |
| U2 | Plan, preview, update, save state and undo | L |
| U3 | New variables, `on_adventure_update`, `changelog` | M |
| U4 | Editor check: "Do running sessions survive this version?" | M |

U1 should come early even if the rest waits: every session started after it can be updated cleanly
later. After U2 the offer of new regions, which appears on loading today, moves into this menu entry.
The assistant in play (#217) can use the same path to bring a change into the running session.

## Tests

Real Test-Lab versions serve as cases:

* 1.5.3 → 1.6.0: additions only.
* 1.6.0 → 1.6.1: scenes are removed.
* 1.1.0 → 1.2.0: all chapters are replaced, so the update must be blocked.
