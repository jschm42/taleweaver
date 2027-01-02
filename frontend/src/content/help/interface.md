---
slug: interface
title: Interface, Keys & Commands
category: Playing
order: 10
summary: The action bar, the journal pages, keyboard shortcuts and the most useful chat commands.
contexts: [game]
related: [playing, getting-started, settings-and-models]
---

## The play view

The stage on the left shows the scene and the characters present; the story feed in the
middle holds the narration, speech bubbles and choices; the action bar under the feed is your
journal dock. Hovering or focusing a card enlarges it and shows its tooltip and key.

With a mouse the action bar stays out of the way: move the pointer anywhere into the strip between
the story and the input field and it slides in. Or press `A` to show it and `A` or `Esc` to hide it
(`Alt`+`A` also works while you type). While the bar is shown, the digits on the cards open them:
`1` for the first card, `2` for the second and so on, `0` for a tenth. If the text field has focus,
digits only work after you opened the bar with its key, so you can still type numbers.

![Play view](/help/gameplay.jpg)

### On a phone

- The characters stand in a row above the story. Swipe the row to see everyone, and tap a
  character to talk, greet or inspect. Items open their menu when you hold them.
- The action bar keeps **Quests**, **Map**, **Hero**, **Log** and **Prompt Ideas**. The
  **More** button (`…`) opens the rest: Hint, Memories, Rest and Auto-Play, and below them
  the scene image, the **Settings** and **Leave Game**. It also shows the chapter, the place,
  the time and your XP.
- The handle on the top edge of the action bar puts the bar away and brings it back: tap it, or
  swipe down and up. Your choice is remembered. Held sideways, the bar always stays visible.
- While the keyboard is open, the character row and the action bar step aside for the story.
- Fights and TaleClash duels use the whole screen. The scroll button opens the battle log or
  the Chronicle. Turned sideways, your cards stand beside the arena.

### On a tablet

To give the story more room, tap the handle on the top edge of the action bar or swipe the bar
down. Tap the handle again or swipe it up to bring the bar back. Your choice is remembered, and a
dot on the handle tells you that a hidden card has something new.

The top bar appears when a mouse reaches the top edge. Without a mouse, open the **More** button
(`…`) in the action bar for the settings, the scene image and **Leave Game**. **Show Top Bar**
in that menu keeps the top bar visible all the time.

## Journal pages

Every page opens in the same full-screen journal. Click a page in the list, press its key, or
use the matching chat command.

| Page | Key | Command | What it holds |
| --- | --- | --- | --- |
| Hero | `C` (`I` for items) | `/sheet`, `/inventory` | Profile, stats, equipment, backpack, talents |
| Quests | `Q` | `/quests` | Current chapter, quests, tracked quest and awards |
| Map | `M` | `/map` | Places you know, exits, travel time and fast travel |
| Log | `J` | – | Checkpoints you can return to |
| Hint | `H` | `/hint` | Calls Buzz, who sells hints for XP |
| Guide | `G` | `/help` | This player guide, with a **Relevant now** section |
| Memories | `R` | – | What the world remembers about you |

Keys work outside text fields; with `Alt` pressed they also work while you type. The game
also uses `A` to show or hide the action bar, `Space` to jump to the latest message (or skip a
spoken line) and `Enter` to focus the input field.

## Useful chat commands

Commands start with `/` and are completed from the command list (and matching targets in the current scene) while you type; press `Enter` to confirm a suggestion.

| Command | Effect |
| --- | --- |
| `/say <text>` | Speak in your hero's voice (plain text is speech by default) |
| `/greet <npc>` | Greet a character briefly |
| `/inspect <target>` | Examine an NPC, item or the area |
| `/take <item>`, `/drop <item>` | Pick up or drop an object |
| `/open <container>`, `/read <item>` | Open containers, read books and notes |
| `/equip <item>`, `/unequip <slot>`, `/consume <item>` | Manage your equipment and consumables |
| `/roll [sides]` | Roll a die (d6 by default, 2–30 sides) |
| `/rest [duration]` | Rest or wait: opens a dialog for the time, or type it (`/rest 8h`, `/rest until 07:00`) |
| `/time_skip <item> \| <duration>` | Pass time with a bed, campfire or similar item (selecting the item opens a dialog for it) |
| `/listen` | Keep quiet and listen to the characters talking |
| `/talent <talent> \| <target>` | Use one of your unlocked talents |
| `/companion wait\|follow` | Tell your companion to stay or follow |
| `/playagent` | Start or stop Auto-Play (see [Auto-Play](help:auto-play)) |
| `/help [topic]` | Open this guide, optionally on a topic (`/help combat`) |
| `/exit` | Leave the session and return to the library |

Context menus on characters, items and exits offer the same actions as buttons. The command
list also has debug commands when debug mode is on (`/debug on`).

## Reading the feed

- **Speech bubbles** show who said what, with the speaker's portrait.
- The **Passages**, **Discoveries** and **Switches** tabs next to the story list exits, seen
  objects and switches of the current scene.
- **Choice dialogs** from scripts pause the story until you pick an option.
- **Cut-scenes** play as short slide shows at chapter starts and key moments.
