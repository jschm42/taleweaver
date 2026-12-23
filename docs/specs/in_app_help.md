# In-App Player Guide

The player-facing help lives inside the app: a searchable guide with a table of contents that
also reacts to the current game situation. It is separate from the creator and developer
documentation under `docs/` (World Builder, scripting engine, specs).

## Content

Articles are Markdown files in `frontend/src/content/help/*.md`. They are bundled into the
frontend with `import.meta.glob` (`?raw`), so the guide works offline, needs no backend and
always matches the installed app version.

Every file starts with frontmatter:

```markdown
---
slug: combat
title: Combat
category: Combat
order: 10
summary: One sentence shown in the topic list and search results.
contexts: [combat]
related: [character-and-inventory, playing]
---
```

| Field | Meaning |
| --- | --- |
| `slug` | Unique id, used in links (`/help/combat`) and `help:<slug>` |
| `title` | Article title |
| `category` | Topic-list group (order in `HELP_CATEGORY_ORDER`) |
| `order` | Position inside the category |
| `summary` | Short description for the list, search and the article header |
| `contexts` | Context tags for the "Relevant now" section (see below) |
| `related` | Slugs shown under "Related topics" |

Supported Markdown: `##`–`####` headings (the table of contents is built from levels 2 and
3), paragraphs, lists, tables (escape pipes in cells as `\|`), blockquotes (`>` renders as a
note callout), fenced code blocks, images and links. `[Label](help:other-slug)` navigates
inside the guide and can name an anchor (`help:combat#loot`).

Screenshots are served from `frontend/public/help/` and referenced as
`![Caption](/help/gameplay.jpg)`. Copy the small variants from `docs/screenshots/small/`.

### Categories

`Getting Started`, `Playing`, `Combat`, `AI Companion`, `Cards & Dice`, `Settings`,
`Reference`. The list order is `HELP_CATEGORY_ORDER` in `frontend/src/help/helpContent.ts`.

## Rendering and UI

* `frontend/src/utils/markdown.ts` is the shared Markdown renderer: it returns semantic HTML
  with `tw-md-*` classes and the heading list, strips frontmatter and rejects unsafe URLs.
  Components sanitize the HTML with DOMPurify. The TaleClash `DuelRulesTab` uses the same
  renderer.
* `frontend/src/assets/help.css` styles the Markdown output and the help center. Inside the
  game hub the colors follow the active skin through the `--tw-*` variables.
* `frontend/src/help/parseHelp.ts` parses frontmatter, builds plain-text search entries and
  scores search hits. Pure module, covered by Node tests.
* `frontend/src/help/helpContent.ts` bundles the articles, categories, search and related
  lookups.
* `frontend/src/components/help/HelpCenter.vue` is the reusable help center: topic list with
  search, "Relevant now" section, article with sticky table of contents on wide screens, and a
  drawer-like topic list on narrow screens.

## Where players reach the guide

* **Portal:** `Player Guide` in the sidebar opens `/help/:slug?` (`views/HelpView.vue`).
  Switching articles replaces the route, so deep links and the back button work. The route
  passes the originating portal section as `?from=` to return there and to tag the context.
* **Game hub:** the `Guide` page (`guide` tab, key `G`). It receives the active context tags
  from `GameView.vue` and shows the matching articles first.
* **Chat command:** `/help` opens the Guide page; `/help <topic>` resolves a slug or prefix
  (for example `/help combat`). It also works while the Play-Agent is active.
* **TaleClash:** its existing Rules tab renders `content/taleclash_rules.md` through the
  shared renderer; the TaleClash article in the guide links players to the lobby.

## Context tags

`frontend/src/help/helpContext.ts` defines the context ids and the pure
`activeHelpContexts(state)` function. `GameView.vue` derives the state from the live session
(`combat`, `agentActive`, `dialogue`, `mechanics`); the portal tags the TaleClash section and
standard pages. `HelpCenter` filters articles whose `contexts` contain an active tag into the
"Relevant now" group.

Add a new context by adding its id to `HELP_CONTEXTS`, mapping the state in
`activeHelpContexts` (or the caller), and tagging the affected articles.

## Tests

`frontend/tests/helpContent.test.mjs` covers the renderer, frontmatter parser, search,
context mapping and validates every article: unique slugs, valid context tags, existing
related slugs, working `help:` links and existing screenshots. Run it with
`cd frontend && node --test tests/helpContent.test.mjs` (all frontend tests:
`npm test`).

## Keeping it current

The guide is player documentation and part of the definition of done for player-facing
changes. See `AGENTS.md`, rule 4: a change to visible gameplay behavior, controls, commands,
settings, models/API keys, Auto-Play or TaleClash updates the affected article (and a
screenshot if the UI changed) in the same task.
