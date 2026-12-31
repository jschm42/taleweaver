# Editor assistant

AI assistant of the adventure editor (roadmap Phase A, milestone 7). It answers questions about the
adventure and proposes changes, in a column beside every editor page. It replaced the one-shot
World-Builder drawer.

| Stage | Issue | State |
| --- | --- | --- |
| Column, page context, conversation | #210 | built |
| Context levels and token estimate | #211 | built |
| Before/after cards, undo, confirmed deletes | #213 | built |
| Prompt suggestions per page | #212 | built |
| New scenes, exits and quests | #214 | built |

## 1. Principles

1. **Nothing changes by itself.** The model only proposes; the author applies.
2. **Same guardrails as the AI validator.** Proposals are the patches of the AI fix pipeline: field
   allowlists, length limits and the script syntax check (`ai_fix_sanitize.py`, `ai_fix_apply.py`).
3. **Unsaved input is safe.** The assistant sees it, and applying a proposal does not lose it.
4. **Few tokens by default.** The page and what belongs to it, not the whole adventure.
5. **Facts come from code.** Where an element is used is searched, not guessed by the model.

## 2. Column

* `components/editor/assistant/AssistantColumn.vue`, in the `aside` slot of `WorkbenchShell`. Opened
  with `Ctrl+K`, the sidebar button or (below `lg`) the button in the top bar.
* From 1280 px on it is docked at the right (22 rem). It sets `--wb-aside-width`, so `UiModal` and
  the toasts leave it free: chapter, quest and script dialogs can be discussed while they are open.
  `data-focus-companion` keeps the dialog's focus trap from taking its keys.
* Below 1280 px it lies over the page, on phones over the full width. Esc closes it.
* Enter sends (not on touch keyboards), Shift+Enter starts a line, **Stop** gives the question back.

## 3. Conversation

* One conversation per adventure, in the browser (`tw_editor_assistant_<adventure id>`, newest 80
  messages). The server stores nothing.
* The client sends the open messages and the summary so far. Above 12,000 characters or 24 messages
  the small model merges all but the newest six into the summary (`assistant_history.py`); the
  client keeps it and does not send those messages again. A failed summary changes nothing.
* Earlier proposals go along with their values and whether they were applied, so "make it shorter"
  works. Failed exchanges stay out.
* Answers are Markdown, sanitized and without images, so that a text inside an imported adventure
  cannot make the browser load an address.

## 4. What the assistant sees

`POST /adventures/{template_id}/editor/assistant` takes `message`, `history`, `history_summary`,
`page` and `context_level`; only the owner may ask. `assistant_context.py` builds the context from
the editor payload (`assistant_world.py`: every element as one row, without images, empty fields and
bookkeeping):

| Part | `page` (default) | `adventure` |
| --- | --- | --- |
| Title, language, tone, rule mode, teaser, premise | short | all fields in full |
| Regions, scenes, characters, items, chapters, quests | id, name, place | in full |
| Element of the open page | in full | in full |
| Elements named in the message (up to 4) and those the open element refers to (up to 6) | in full | in full |
| Neighbours (content of a scene, scenes of an exit) | shortened | in full |
| Unsaved input of the page | yes | yes |
| Every place that uses the open or named elements (`assistant_references.py`) | yes | yes |

**Whole adventure** is a switch above the input. It starts off whenever the editor opens, so the
large context is never left on by accident. The line below it shows the size of the next message for
both levels: `POST .../editor/assistant/page-info` builds the real prompt of the page for each level
and measures it like the token budget (`estimate_tokens`, characters / 4, no model call); the client
adds the conversation. It is measured again when the page changes and after applying
(`usePageInfo.ts`).

The model may not rewrite a field it only sees shortened. The answer comes from the complex model
through the provider chain of the AI fixes: `answer`, up to three `proposals`, `history_summary`,
`summarized_messages`, `error` (HTTP status 200, so that a retry is possible).

## 5. Suggestions

Up to four suggested messages stand under the input while it is empty (`assistantSuggestions.ts`),
without a model call:

1. **Fix: ...** for up to two structural findings of the open element. `page-info` returns them
   (`assistant_findings.py`: the location or the message names the element; Overview and Validation
   show the most severe findings of the adventure).
2. A fixed catalog per page type. Entries can depend on the element: "Furnish this room" only shows
   for a scene without decorations, "Give this character a goal" only without one.

A click sends the message. Suggestions are English, so the request carries `suggested: true` and the
assistant answers in the language of the author's own messages. Findings that an applied proposal
caused have a **Suggest a fix** button on its card.

## 6. Page registry

`composables/editor/assistant/`:

* `editorPageInfo.ts` lists every editor page. Pages with `settings` edit the adventure's own fields.
* `useAssistantPage(() => ({ page, label, targetType, targetId }))` registers the element of a form;
  the innermost registration counts, so an open dialog wins over its page. `null` while closed.
* `useAssistantFormDraft({ kind, draft, saved })` registers its values. Only changed fields are sent
  (`assistantDrafts.ts`).

A new editor form registers itself with these two calls and gets an entry in the suggestion catalog. Registered today: characters, items,
scenes (texts, scripts, checks, dynamic zone), exits, playable characters, chapters, quests,
regions, cut-scenes, scripts, the init script and all adventure settings.

## 7. Proposal cards

* Each card shows the title, the summary and every changed field **before and after**: a line diff
  for scripts, guards and lists, else both texts (`AssistantFieldChange.vue`). The server adds the
  stored values (`previous`, `assistant_proposals.py`).
* Every field can be left out; a new element only as a whole, and with it the patches that complete
  it (`assistantProposals.ts`). Only the selected part is sent and stays on the card.
* **Deletions** (`delete_scene`, `delete_exit`, `delete_npc`, `delete_object`, `delete_quest`) are
  always a card of their own with one patch; the server refuses anything else. The card lists the
  places that still name the element, and the author confirms in a dialog. They run through the
  editor's delete endpoints (`ai_fix_delete.py`).

### Applying

`POST .../editor/assistant/apply` with the proposal; no model call. The structural validation runs
before and after, and the card shows only the findings the change caused (`new_findings.py`, shared
with the change sets). The editor then reloads silently and each registered form gets its unsaved
values back, except the fields the proposal changed. Forms that keep their values over a reload
(`survivesReload`) take over exactly the changed fields. Unsaved combat and companion settings of a
character cannot be put back; the author is asked first.

### Undo

Applying stores the difference of the database rows in `editor_changes` (`assistant_changes.py`,
`engine/adventures/template_state.py`, `json_changes.py`): every changed value with its path, before
and after; list items are found by their id. `POST .../assistant/changes/{id}/undo` puts the old
values back, recreates deleted rows and removes created ones. It works while every changed value is
still what the proposal made of it; otherwise it answers 409, names the place and changes nothing.
Edits elsewhere, also in another chapter or field of the same element, do not matter. The newest 50
changes per adventure are kept.

## 8. What can be changed

Edit fields of scenes, exits, characters, items, playable characters, chapters and the adventure,
including inline scripts and guards; create scenes, exits, characters, items and quests; delete scenes, exits, characters,
items and quests.

### Creating elements

"Create an apartment for this character in the tower" becomes one proposal: `new_scene`, `new_exit`
from the tower, and an `npc` patch that moves the character. `ai_fix_create_rules.py` decides what may
be created, `ai_fix_create.py` applies it with the code of the editor's create endpoints
(`world_create.py`, `entity_create.py`, `create_template_quest`).

- The server sorts the patches: scenes, items, characters, exits, quests, then changes of existing
  elements. Later ones may refer to earlier ones; each proposal only knows its own creations.
- `new_exit` has its route `FROM->TO` as id and is bidirectional unless the proposal says otherwise.
  A second exit on the same route and a lock without a lock description are refused.
- A new scene without `section_id` joins the region of the scene it is connected to. Planned regions
  are refused: they are built with the Region Builder, and a single scene would mark them as built.
- `new_quest` accepts the hard rules, the guard, the chapter and the region; unknown ids are refused.
- One creation that cannot work drops the whole proposal, with the reason. Applying is all or nothing.
- On the card a new element is left out as a whole. Everything that needs it is left out too.
- A new scene the player cannot reach shows up in the findings after applying.
- Undo answers 409 when something that stays is in the new scene, leads there or starts there.

Not possible: new chapters, regions, cut-scenes, awards and global scripts, and changes of existing
quests.
