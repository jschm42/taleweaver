---
trigger: glob
globs: backend/engine/cards/**/*.py,frontend/src/content/taleclash_rules.md
---

# TaleClash Player Rules Must Stay in Sync

The compact, player-facing English rules shown in the TaleClash lobby **Rules** tab live in:

`frontend/src/content/taleclash_rules.md`

Whenever you change **any** gameplay rule in `backend/engine/cards/` — turn phases, starting Vitality, deck size/copy/legendary limits, roll-off, Ember rules, dice actions, dice prices (including matching dice), combat/strike-back/blocking, card kinds, seals, keywords, or fatigue — you **must** update `frontend/src/content/taleclash_rules.md` in the same task.

Guidelines for `frontend/src/content/taleclash_rules.md`:
- Keep it **compact and readable** for players (strictly in English).
- **No technical details**: no file paths, function names, JSON keys, enum names, or API routes.
- Use simple Markdown headings, bullet lists, and tables matching the existing structure.
- Verify every number and keyword matches the actual engine code.
