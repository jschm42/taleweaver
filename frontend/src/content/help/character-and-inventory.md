---
slug: character-and-inventory
title: Character Sheet, Inventory & Equipment
category: Playing
order: 30
summary: Read your hero sheet, manage the backpack, equip gear, combine items and use talents.
contexts: [inventory, game]
related: [combat, playing, interface]
---

## The hero page

Press `C` or pick the Hero card in the action bar. The character sheet is organised in tabs:
profile and vitals, attributes, equipment and backpack, talents and status effects. The active
companion has its own page; open it from the character's context menu or the sheet's subject
switch.

![Character sheet and backpack](/help/character-sheet.jpg)

- **Vitals** — health, stamina and mana (when the adventure uses them). They recover with
  rest, consumables, healing abilities or scripted events.
- **Attributes** — strength, dexterity, constitution, intelligence, wisdom and charisma.
  They add to skill checks and attack rolls; adventures with progression can grant attribute
  points on level-up.
- **Talents** — special abilities unlocked in the adventure. Use one from the sheet or with
  `/talent <name> | <target>`.
- **Status effects** — temporary blessings, curses and conditions; combat abilities and
  scripts can add or remove them.

The narrator knows your hero's personality and goal. They color how your hero speaks, moves and
reacts, but what your hero does is always up to you.

## Backpack and equipment

Items you carry appear in the backpack grid. Right-click or long-press an item (or click it)
for its context menu:

- **Equip / Unequip** — put weapons, armour and trinkets into their slots. Equipment changes
  your stats and combat values immediately.
- **Consume** — use potions, food and other consumables.
- **Open** — open a container you carry (bags, boxes) and move things in or out.
- **Read** — read books, letters, notes and signs in a text panel.
- **Switch / Flip** — toggle items with switch states (such as a lantern, phone, remote or
  handcuffs) from the scene, backpack or an equipment slot.
- **Combine** — combine two items into something new, for example a key part or a tool.
- **Give to companion** — hand an item to your active companion. Quest items stay with the
  hero.
- **Inspect** — examine the item's description and details.

Drag or use the context menu to move items; quantities stack automatically. Items with a
rarity glow are usually important or valuable. Some items cannot be picked up, equipped,
removed, used or given away until a story condition is met; the game tells you why when you try.
Items with limited **charges, fuel, ammo, or durability** show a counter badge (for example `3/5`)
in the backpack and on equipment slots, and turn red at `0/5`. Multi-use consumables stay in your
backpack until the counter reaches zero. Identical items in your backpack (same origin, switch
state, and remaining resource) group into a single tile with a `×N` count; actions act on one
item, while **Drop multiple**, **Give**, and **Put In** let you pick how many to move.

Some items are **stacks**: coins, arrows or potions that count as one item with a quantity, shown
as `×12` on the tile. Whatever you pick up is added to your stack. Dropping or giving the item
moves all of it; choose **Drop multiple** or **Give some**, or type an amount such as
`give 5 coins to the innkeeper`, to move a part. Using a stacked item takes one. Some stacks have
a carry limit; what you cannot carry stays where you are.

## The companion page

When a companion travels with you, open its page from the context menu (**Inspect**) or the
sheet. You can give items, take them back, equip the companion, switch its combat abilities on
or off and tell it to **Stay here** or **Follow me** with `/companion wait` or `/companion
follow`.

## Talents and progression

Talents are adventure-defined abilities, from lockpicking and tracking to magical sight.
Some cost mana or have a cooldown; the sheet shows the details. Adventures with progression
track experience (XP): quests, chapters, fights and discoveries grant XP, and the hero can
reach new levels and spend attribute points. XP is also what Buzz
asks for his hints.
