---
slug: playing
title: How a Turn Works
category: Playing
order: 20
summary: What happens when you act, how the engine checks your actions, and how to describe them well.
contexts: [game, mechanics, dialogue]
related: [interface, combat, character-and-inventory, dialogue-and-quests]
---

## Your action

Type what your hero wants to do and press Enter. You can write freely: "I search the desk
for a key", "I ask the innkeeper about the missing girl", "I listen at the door". The engine
reads your intent, checks it against the world state and then the Game Master narrates the
result.

Every turn runs in two passes:

1. **Mechanics** — the local RPG engine validates the action against the rules: exits, locks,
   inventory, dice rolls, NPC stats and adventure scripts. Impossible actions fail here.
2. **Narration** — the storyteller turns the validated result into prose, dialogue and panel
   art. It never invents items, unlocks or quest completions on its own.

That means success is decided by the game state, not by persuasive wording. If a door is
locked, asking the narrator nicely does not open it; finding the key or the code does.

## Good prompts

- **Be concrete:** name the object or person you mean. "I take the brass key from the desk"
  works better than "I take everything".
- **One action per turn:** a single clear intent gives the engine the best chance to resolve
  it correctly. A short sentence about how you do it is fine.
- **Ask and talk plainly:** plain text is speech by default. `/say <text>` forces speech, and
  `/inspect <target>` examines something closely.
- **Use the interface for concrete actions:** clicking an item, exit or context-menu entry
  sends the exact command, which avoids ambiguity.
- **Look around when stuck:** the scene tab, the **Discoveries** panel and the map show what
  is present, which exits exist and which are still locked.

## Dice and rules

Risky actions require a check. The engine rolls a d20, adds the relevant attribute (and +2 for
an item or talent that clearly helps) and compares the result with the difficulty: easy 16,
medium 20, hard 24 or very hard 28.

| Result | When | What it means |
| --- | --- | --- |
| Critical success | You roll a 20 | It works, and a little better than hoped |
| Success | You reach the number | It works |
| Narrow success | You miss it by 3 or less | It works, but at a price, often 10 stamina |
| Failure | You miss it by more | It does not work |
| Fumble | You roll a 1 | It does not work and makes things a little worse |

After a failure the same attempt fails again until something has changed: a new item, a new
chapter or a better attribute. Another approach is always a new attempt.

Some answers in a conversation are risky too. They show the attribute, the difficulty and your
chance before you choose. The die then rolls in front of you; press a key or tap it to skip.

Attack rolls work the same way against the target's armour. With `/roll` you can roll a die
yourself just for fun.

Depending on the adventure's rule mode, checks range from strict tabletop rules to a lighter
story mode where the narrator has more freedom. The hero sheet shows whether a session uses
mechanics.

## Time, memory and world

- Adventures with a clock advance in-game time with each action; some actions cost more
  minutes than others. The clock in the action bar shows the current time.
- To let time pass, choose **Rest** in the action bar or type `/rest`. Pick a few hours, until
  morning or until nightfall in the dialog, then confirm. Characters go about their day meanwhile,
  and something may interrupt you. Whether a rest also heals or changes status effects is up to
  the adventure. The card is there while the adventure's clock runs and its author allows resting
  anywhere; without a clock `/rest` is a short break the Game Master describes.
- Beds, campfires and similar things offer their own times: select the item, or choose **Use** in
  its menu, and pick one. Some strange devices even turn the clock back. Then only the time
  changes; what you did stays done.
- While you rest, the hours pass over the whole screen in the look of the adventure. Tap, click
  or press `Space` to skip this.
- In some adventures characters have a daily routine: they work, eat and sleep in different
  places. If someone is not there, come back at another hour or ask a person who knows them.
- Some places look different at dawn, dusk or night: the picture fades over when the time of
  day changes.
- Shops and gates can have opening hours. A closed exit says **Closed** on its tile, with the time
  it opens when that is known. Come back then; you can always leave a place that has closed.
  Fast travel does not lead through closed exits.
- NPCs remember what you did. The **Memories** page collects what the world knows about you.
- Companions travel with you, carry items, fight at your side and follow simple orders.
- Checkpoints are saved along the way; **Log** lets you return to an earlier milestone.
- Scripts can start NPC conversations between characters; `/listen` makes you overhear them.

## When something goes wrong

- If the Game Master is still resolving a turn, wait a moment before sending the next one.
- A rejected or failed action is narrated as a failure, not as success. Try another approach.
- If no text arrives, check the portal banner for missing API keys or a model problem (see
  [Settings & Models](help:settings-and-models)).
