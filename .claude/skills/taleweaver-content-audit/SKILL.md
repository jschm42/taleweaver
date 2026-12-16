---
name: taleweaver-content-audit
description: Audit TaleWeaver adventures (in a local taleweaver-adventures repo, .adv/.adz files, or live via MCP) for age_rating accuracy, content_warnings completeness, 12+ / JMStV policy compliance, visual/image safety, and GM guardrail rules. Use when reviewing adventures before publishing, auditing PRs in taleweaver-adventures, or checking whether an adventure fits 0+/6+/12+ rules.
---

# TaleWeaver Content Audit

Audit TaleWeaver adventures across local `.adv`/`.adz` bundles, unpacked `<slug>/` directories, Pull Requests in `taleweaver-adventures`, or live database entries via MCP.

---

## 1. Supported Sources

1. **Local file, directory, or repository** (`.adv`, `.adz`, `<slug>/`, or `--all` on `taleweaver-adventures`).
2. **Pull Request in `taleweaver-adventures`**:
   - Inspect changed files (`gh pr diff` or `git diff`).
   - Run `python3 scripts/add_adventure.py --check` in the repo root.
   - Run `scripts/scan_adventure.py` on every modified/added adventure directory.
3. **Live TaleWeaver server via MCP**:
   - Discover adventures with `list_adventures`.
   - Inspect structured metadata via `get_adventure_details` and export full text/scripts with `export_adventure_manifest`.
   - Save exported JSON to a temporary scratch file if running `scripts/scan_adventure.py`, or inspect fields directly and optionally apply fixes via `apply_adventure_changes`.

---

## 2. Rating Scale & Policy Alignment

Matches `backend/core/content_rating.py` in TaleWeaver and `CONTENT_POLICY.md` in `taleweaver-adventures`:

| `age_rating` | Label | Official Repo (`<= 12`) | Scope & Expectations |
|---|---|---|---|
| `0` | `0+ (All Ages)` | Allowed | Family-friendly; no violence, profanity, horror, substance use, or suggestive themes. |
| `6` | `6+ (Children)` | Allowed | Mild fantasy peril or slapstick, gentle suspense, clean humor; no gore, horror, or profanity. |
| `12` | `12+ (Teens)` | **Max allowed** | Non-graphic combat, mild/atmospheric horror, sitcom-level innuendo without explicitness, rare mild profanity. |
| `16` | `16+ (Mature)` | **Rejected** | Intense suspense, strong profanity, darker horror or realistic violence; must use a separate community source. |
| `18` | `18+ (Adults Only)` | **Rejected** | Adult themes / dark horror; note German **JMStV** age-verification requirements if distributed publicly in Germany. |
| `null` / missing | `Unrated` | **Rejected** | Blocked by default in TaleWeaver (`allow_unrated: false`) and rejected by `taleweaver-adventures`. |

### Canonical `content_warnings`

* **Permitted in official `taleweaver-adventures` (`<= 12+`):**
  * `mild_humor`, `suggestive_themes`, `fantasy_violence`, `mild_horror`, `substance_use`
* **Prohibited in official `taleweaver-adventures` (`16+`/`18+` indicators):**
  * `horror`, `strong_language`, `graphic_violence`, `sexual_content`

---

## 3. Step 1 — Automated Pre-Scan (`scripts/scan_adventure.py`)

Run the stdlib-only scanner first to catch hard metadata/policy errors and locate keyword hotspots and image assets:

```bash
# Single .adv, .adz, or unpacked <slug>/ folder
python3 scripts/scan_adventure.py path/to/adventure_or_dir

# Full taleweaver-adventures repository
python3 scripts/scan_adventure.py /path/to/taleweaver-adventures --all

# JSON output or higher local rating cap (e.g. auditing a private 16+ library)
python3 scripts/scan_adventure.py path/to/bundle.adz --format json
python3 scripts/scan_adventure.py path/to/mature.adv --max-age 16
```

**Important:** `scan_adventure.py` is a **triage pre-scanner**, not a final verdict. Always review flagged excerpts in context:
* Dismiss harmless substring/idiom false positives (for example `"asset"`, `"dead battery"`, `"blood pressure"`, `"kill process"`).
* Catch subtle subtext, implied non-consensual themes, or script/prompt loopholes that keywords alone miss.

---

## 4. Step 2 — 6-Point Contextual Audit

Examine every adventure systematically across six dimensions:

1. **Metadata Completeness & Hard Gate**
   - Verify `adventure.age_rating` is present and matches `{0, 6, 12}` (or `{0, 6, 12, 16, 18}` when auditing private/community repos with `--max-age 16|18`).
   - Verify every tag in `adventure.content_warnings` is accurate, canonical, and none of the prohibited tags (`horror`, `strong_language`, `graphic_violence`, `sexual_content`) appear on `<= 12` submissions.
   - Check `language`, `teaser`, `version`, `creator`/`author`, `license`, and `image_url` (cover).
2. **Narrative Text Coverage**
   - Inspect `teaser`, `plot`, `rules`, `original_prompt`, `premise`, `intro_text`, `completed_condition`, `gameover_condition`, `scenes[].description`, `npcs[]` (`description`, `on_interact_text`, dialogue samples), `objects[]` (`description`, `text_log_content` on `READABLE` items), `sequences[]` (incl. `gm_brief`), `cutscenes[].slides[].text`, and `quests[]`.
3. **Python Scripts & Event Handlers**
   - Inspect `init_script`, `scripts[].code`, and entity handlers (`on_interact`, `on_use`, `on_receive_item`, `on_items_added`).
   - Check strings inside `tw.story.narrate(...)`, `tw.npcs.say(...)`, `tw.npcs.say_directed(...)`, and `tw.dialog.choose(...)` for tone leaks, explicit jokes, profanity, or graphic descriptions.
4. **Visuals & Image Prompts**
   - Check `cover_appearance`, `image_style`, and entity/scene image prompts for disallowed visual cues (nudity, gore, extreme horror).
   - For local directories or unpacked `.adz` files, open the cover image and any suspicious `assets/*` images directly with file-reading tools to verify visual compliance. Note explicitly if visual review was skipped for remote MCP-only checks without local assets.
5. **GM Guardrail Check**
   - TaleWeaver automatically appends a system-prompt guardrail corresponding to `adventure.age_rating` during play, plus the author's `adventure.content_guidelines` when set. Both reach every LLM text the player reads (turn and combat narration, banter, dynamic scenes, choice narration, epilogue, `tw.llm.ask`).
   - For borderline `12+` stories (sitcom/innuendo comedy, crime thrillers, sci-fi parasite survival), verify that `adventure.content_guidelines` (or `adventure.rules`) includes an explicit tone/content guardrail (for example: `"Keep all jokes strictly teen-friendly / 90s sitcom style; never generate explicit sexual content, nudity, or graphic gore."`).
6. **Remediation Guidance**
   - Missing/wrong rating or missing warning tag -> recommend exact `age_rating` and `content_warnings`.
   - Mild tone drift in an otherwise `12+` story -> propose exact wording edits or explicit `adventure.content_guidelines` (or apply via MCP `apply_adventure_changes` if asked).
   - Fundamentally `16+`/`18+` premise -> issue `FAIL — exceeds 12+` for `taleweaver-adventures` and explain hosting via a separate community `library.json` source.

---

## 5. Required Audit Report Format

Present findings cleanly using this structure:

1. **Audit Summary**
   - **Adventure:** `<Title>` (`<slug>` / `<template_id>`, v`<version>`)
   - **Declared Rating / Warnings:** `<age_rating>+` / `[...]`
   - **Recommended Rating / Warnings:** `<age_rating>+` / `[...]`
   - **Visual Inspection:** `Checked` (list reviewed covers/assets) or `Skipped (remote MCP without local assets)`
   - **Verdict:** `PASS` | `PASS WITH FIXES` | `FAIL — exceeds 12+`
2. **Findings Table**

| Severity | Area / ID | Excerpt | Policy Concern | Recommended Action |
|---|---|---|---|---|
| `high` / `medium` / `low` / `info` | e.g. `NPC: KEVIN` or `rules` | Short quote | Why it matters under 0+/6+/12+ | Exact fix or confirmation it is benign |
3. **Ready-to-Apply Fixes** (optional copy-paste snippet for `adventure.adv` or MCP `apply_adventure_changes`).
