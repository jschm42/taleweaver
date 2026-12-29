# Multiplayer (Phase M)

Status: draft concept, not implemented. Starts after release 1.0. Issues [#277](https://github.com/jschm42/taleweaver/issues/277) to [#285](https://github.com/jschm42/taleweaver/issues/285). The blocker [#276](https://github.com/jschm42/taleweaver/issues/276) is done.

Two to four players on the same server share one adventure world. Every player has an own hero and moves freely. Heroes in the same scene see the same story. Members of a group who stand in the same scene fight together.

Not part of this: player versus player, play across servers, public matchmaking.

## 1. Current state (Dec 2026)

- `SessionState` belongs to one user and one avatar. It mixes world state (`entity_states`, `exit_states`, clock, quests, chapter) with player state (location, hero, history).
- `resolve_session_state(..., user_id=...)` only lets the owner in.
- Nothing prevents two turns of the same session from running at the same time.
- Only the request that sends a message receives its stream. There is no push channel.
- A fight has one `PLAYER` and at most one companion (`combat["party"]`).
- A turn is saved in steps and holds no SQLite write lock while a model answers (#276, done; see [turn_transactions.md](turn_transactions.md)).
- Docker starts two server processes by default (`WEB_CONCURRENCY`), so locks and events cannot live in memory.

## 2. Decisions

| Question | Decision |
| --- | --- |
| Who can join? | Users of the same server with the host's invite code; at most 4 players. |
| Which adventures? | Only those whose author switches `multiplayer` on. |
| Is a group needed to meet? | No, only to fight together. |
| Do players wait for each other? | Only within one scene, where turns run one after another. |
| Who pays for a turn? | The acting player, by the existing key policy. |
| Can the narrator play another hero? | No, never. |
| Offline players? | Their hero rests: no target, never waited for. |
| Who restores a save? | The host, for the whole world. |

## 3. Data model

| Table | Content |
| --- | --- |
| `game_sessions` | The world: host (`user_id`), title, status, `max_players`, hash of the invite code |
| `session_worlds` (new) | Shared state: world part of `entity_states`, `exit_states`, clock, quests, chapter, world memories, `version` |
| `session_states` | One row per player: `user_id`, `avatar_id`, `current_scene_id`, discovered scenes, compressed history, preferences, personal reserved keys |
| `session_members` (new) | `role` (host / player), `status`, `group_id`, `last_seen_at` |
| `session_groups` (new) | Leader and invitations |
| `session_events` (new) | Event feed: increasing id, audience, type, payload |

`WorldScene`, `WorldEntity` and `WorldExit` rows stay keyed by `session_id` and are shared. A single-player session is a world with one member, so there is one code path.

Every reserved `entity_states` key is registered as `world`, `player` or `group`:

| Scope | Examples |
| --- | --- |
| world | entity overrides, `__script_vars__`, `__game_clock__`, `__routines__`, `__dynamic_zones__`, `__completed_sequences__`, fights (per scene) |
| player | `__hero__`, `__agent__`, `__pending_dialog__`, `__cutscene__`, `__party__`, `__npc_memory__`, `__travel__`, `__respawn__`, `__prompt_suggestions__` |
| group | membership and invitations (own table) |

## 4. A turn

1. Check membership and reserve the hero's scene: a lease in the database with an expiry.
2. Save the player message and commit.
3. Pass 1 and Pass 1.5 work on a snapshot of the world and of the acting player.
4. Merge the changes into the current world version in one short transaction: only changed keys, as `entity_state_merge.py` does within a turn today. If another turn changed the same entity, the later change is reverted and becomes a rule violation.
5. Pass 2 narrates the merged result, so it never tells what did not happen.
6. Save the narration, write events for the audience, release the scene.

Turns in different scenes run in parallel. Turns in the same scene queue up.

### Prompts and guardrails

- CURRENT STATE gets an OTHER HEROES block with name, appearance and visible condition. It is empty in single player.
- The narrator never writes speech, decisions or actions of other heroes.
- Pass 1.5 reverts every change to the inventory, vitals or location of a hero that is not acting. Text of other players is data, never an instruction.
- Items change between heroes only with the receiving player's consent.

## 5. Shared and personal

| Area | Rule |
| --- | --- |
| NPCs, objects, locks | Once in the world; an item has one holder |
| Quests, chapters | Shared progress, every member gets the XP |
| Inventory, stats, awards, map | Per player |
| Companion | Follows one hero, fights for that hero's group |
| NPC memory | Per hero |
| Clock | Ticks when a player acts for the second time since the last tick |
| `travel_minutes` | Advances the clock only when all active players travel together |
| Choice dialog | Belongs to the player who caused it; the NPC is busy meanwhile |
| Cut-scenes | Chapter cut-scenes for every member, scene cut-scenes for those present |
| Win / game over by script | For the whole world; a single defeated hero respawns |

Chat messages carry an author and an audience: the members present when they were written. History, prompts and compression respect it, so nobody sees what their hero missed.

## 6. Live updates

`GET /{game_id}/events` is a Server-Sent Events stream over `session_events` with `Last-Event-ID`. The server filters every event by the hero's perception. Open streams hold no transaction while idle. Presence (online, idle, offline) comes from the stream.

`/say <text>` reaches the players in the scene and `/g <text>` the group, both without an LLM call.

## 7. Groups

- Invite, accept, decline, leave; the leader removes members and hands over the lead.
- One group per hero. It lasts across scenes and while members are offline.
- "Travel together" offers members in the same scene to follow the leader. Nobody is moved without agreeing.

## 8. Group combat

- `combat["heroes"]` replaces `combat["player"]`. Every hero has an own actor id, initiative and turn.
- All group members in the scene join; members who arrive later join in the next round. Others watch.
- A turn lasts 90 seconds (host setting), then the hero skips the round. Offline heroes are skipped at once.
- Enemies choose among all standing heroes and companions (at most two companions).
- A hero at 0 HP is downed and can be brought back with a healing item. The fight is lost when all heroes are down.
- Full XP for every participant. Loot goes to the first who takes it.
- Enemies get 50 % more HP per additional hero; a simulation test confirms the default. Builds on the scaling of [#231](https://github.com/jschm42/taleweaver/issues/231).

## 9. Adventures and scripts

- Column `multiplayer`: `{enabled, min_players, max_players}`, off by default, registered as a [feature module](feature_modules.md).
- `tw.player` stays the acting hero. New `tw.players`: `all`, `here`, `group`, `count`, `get(id)`.
- `on_enter_scene` runs per hero; `once` stays once per world.
- The validator reports an adventure with too few heroes as an error, and scripts that teleport or end the game as warnings.

## 10. Security

- Every session endpoint checks membership; `tests/test_session_ownership.py` covers outsider, member, removed member and host.
- Host-only: delete, restore, debug mode, world settings.
- Invite codes are stored as hashes and joining is rate-limited.
- Personal API keys are used only for the turns of their owner.

## 11. Order

| Step | Issue | Effort | Needs |
| --- | --- | --- | --- |
| Blocker (done): no write lock during LLM calls | [#276](https://github.com/jschm42/taleweaver/issues/276) | M | - |
| M1 World and player state | [#277](https://github.com/jschm42/taleweaver/issues/277) | L | #276 |
| M2 Open, invite, join | [#278](https://github.com/jschm42/taleweaver/issues/278) | M | M1 |
| M3 Live updates and presence | [#279](https://github.com/jschm42/taleweaver/issues/279) | M | M1 |
| M4 Several heroes in one scene | [#280](https://github.com/jschm42/taleweaver/issues/280) | L | M2, M3 |
| M5 Independent turns | [#281](https://github.com/jschm42/taleweaver/issues/281) | L | M4 |
| M6 Groups | [#282](https://github.com/jschm42/taleweaver/issues/282) | M | M4 |
| M7 Group combat | [#283](https://github.com/jschm42/taleweaver/issues/283) | L | M6 |
| M8 Story, scripts, dialogs, endings | [#284](https://github.com/jschm42/taleweaver/issues/284) | L | M5 |
| M9 Switch, validator, guide, test world | [#285](https://github.com/jschm42/taleweaver/issues/285) | M | M7, M8 |

Everything stays behind a server switch until M9 is done.
