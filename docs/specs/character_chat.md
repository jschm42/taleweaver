# Character Chat (Phase C)

Status: draft concept, not implemented. Issues [#298](https://github.com/jschm42/taleweaver/issues/298) (C1), [#299](https://github.com/jschm42/taleweaver/issues/299) (C2) and [#300](https://github.com/jschm42/taleweaver/issues/300) (C3).

In "My characters" a player starts a chat with 1 to 5 characters of their library. The characters answer in their role. Chats are saved, can be continued at any time, and wear one of the dialog skins.

Not part of this: Game Master, narration, dice, inventory, quests, clock. A chat never changes a character sheet or an adventure.

## 1. Player flow

1. "My characters" has a **Chats** area with all saved chats, latest first.
2. **New chat**: pick 1 to 5 characters, a skin and an optional one-line situation ("By the campfire at night"). A **Chat** action on a character opens the dialog with that character preselected.
3. The player writes, one or more characters answer. Every message is saved at once.
4. Opening a chat continues it at the same place. Title, situation and skin can be changed at any time, and a chat can be deleted. The first title is made of the characters' names.

## 2. Decisions

| Question | Decision |
| --- | --- |
| How many LLM calls? | One per player message for the whole group. |
| Who answers? | A single character always. In a group 1 to 3; a character addressed by name always does. |
| Do characters talk to each other? | Yes, they may react to each other. **Let them talk** plays one round without a player message. Nothing runs without a player action. |
| What does the model know? | Name, role, personality, description, goal, appearance, tags. No stats, talents or vitals. |
| Who is the player? | Themself. The characters know them as "Gamer", never by the account name. Playing as an own character comes with C3. |
| What may a reply contain? | Speech and short gestures. No narration paragraphs, no lines for the player. |
| Language? | The language the player writes in. |
| Content limits? | The server's maximum age rating (`read_age_rating_policy`), because no adventure sets one. |
| Models? | Complex model for replies, small model for the summary, keys by the existing key policy. |
| Skins? | The twelve skins of `skinRegistry.ts`. No "Auto", because there is no adventure tone. The skin changes the look only. |
| Edited character? | The chat uses the current library sheet. |
| Deleted character? | The chat keeps a copy of the profile text and stays usable; initials replace the portrait. |

## 3. Data

Own tables, not `GameSession`: that needs an avatar and brings world state and checkpoints.

- `character_chats`: `user_id`, `title`, `situation`, `ui_skin` (an id of `core/ui_theme.py`), `members` (JSON: character id and profile copy), `summary`, the last summarized message, last activity.
- `character_chat_messages`: `chat_id`, sender (`user` or `character`), speaker id and name, text, time. One row per character reply.

## 4. Backend

- Routes under `/api/character-chats`: create, list, open with paged messages, update, delete, send (streamed), retry. Every endpoint checks the owner and answers 404 for foreign chats. Characters are loaded for the current user only.
- `backend/engine/character_chat/` holds prompt, reply splitting and summary. It does not import `backend.api`.
- The model marks each reply with the member's short key (`@c1:`), so equal names cannot be mixed up. The server splits the stream at the marks. Text without a mark belongs to the first character.
- Prompt order: static system prompt (rules, profiles, situation), summary, recent messages, latest message. The recent messages are condensed in blocks, so the prompt start stays cacheable.
- `character_persona_summary` moves from `engine/cards/banter.py` to `engine/characters/` and serves duel remarks and chats.
- The player message is committed before the LLM call and the replies after it, so no write transaction is open while the model writes (see [#276](https://github.com/jschm42/taleweaver/issues/276)).
- One reply runs per chat at a time; a second send answers 409. After a failed call the player message stays, and retry does not duplicate it.

## 5. Frontend

- Routes `/characters/chats` and `/characters/chats/:chatId`.
- The list and the new-chat dialog are Workbench UI. The chat itself is a full-screen `tw-skin` root with `data-skin`: cast with portraits, one bubble per reply, input, **Let them talk** (groups only) and **Retry**.
- On phones the cast becomes a row above the messages.

## 6. Stages

| Stage | Issue | Content | Effort |
| --- | --- | --- | --- |
| C1 | [#298](https://github.com/jschm42/taleweaver/issues/298) | Tables, API, group replies, summary | M |
| C2 | [#299](https://github.com/jschm42/taleweaver/issues/299) | Chat list, new-chat dialog, chat screen, skins, Player Guide | M |
| C3 | [#300](https://github.com/jschm42/taleweaver/issues/300) | Read aloud, play as a character, change the cast, export | M |
