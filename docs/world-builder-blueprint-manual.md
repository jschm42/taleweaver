# World-Builder Blueprint Manual

This manual shows you how to steer TaleWeaver's World-Builder with a **blueprint**: structured tags in the **Story Idea & Context** field. You can pin down anything from the chapter outline to a single door code or event script. Anything you leave out, the World-Builder invents itself.

It starts small and adds one layer at a time, then gives ready-to-use recipes for common puzzles. For the complete list of tags and keys, see the [Blueprint Syntax Reference](world-builder-syntax.md). For the `tw` script API, see the [Scripting Engine](scripting_engine.md).

---

## 1. When to use a blueprint

| You want... | Write... |
| :--- | :--- |
| A surprise adventure from a mood or idea | Plain text only. No tags are needed. |
| A fixed chapter outline | A few `[Sequence]` tags. |
| Specific characters, places or items | Add `[NPC]`, `[Scene]` and `[Item]` tags. |
| Puzzles that are guaranteed to work | Fix the codes, key items, guards and switch states. |
| Custom game logic | Add `[Rule]` and `[Script]` blocks. |

Every layer is optional, and you can mix them: fix one puzzle in detail and leave the rest of the world to the AI.

---

## 2. Quick start

Paste this into **Story Idea & Context** and generate:

```text
A lighthouse keeper's apprentice discovers that the light has been sabotaged
on the night a storm brings a ship full of refugees to the reef.

[Sequence: 1] The Dark Tower
The lamp has gone out and the keeper is missing.

[Sequence: 2] The Saboteur
The apprentice finds out who put out the light, and why.

[Sequence: 3] Light the Lamp
The ship must be guided past the reef before dawn.
```

The text before the first tag is the **premise**. Each `[Sequence]` becomes one chapter, in this order. The World-Builder creates all the scenes, characters, items and puzzles.

---

## 3. Anatomy of a blueprint

```text
Premise text: world, tone, protagonist, twist ideas.        <- free text before the first tag

[NPC: KEEPER] Old Haldor                                     <- tag: kind, ID, name
in: LAMP_ROOM                                                <- key: value  (fixed)
hp: ~30                                                      <- key: ~value (hint)
hidden: ?                                                    <- key: ?      (AI decides)
Gruff, loyal, hides a gambling debt. Talks to @SMUGGLER.     <- free text, @ID reference
on_defeat: |                                                 <- multi-line script
  tw.flags.set('KEEPER_DOWN')
  tw.story.narrate("The old man slumps against the railing.")
```

- **Tag:** `[Kind: ID] Name`. The ID is how other blocks refer to this entity. IDs are converted to `UPPER_SNAKE_CASE`, so `old keeper` becomes `OLD_KEEPER`. If you write a number (`[NPC: 1] Old Haldor`), the ID is made from the name (`OLD_HALDOR`).
- **Keys:** `key: value` lines set exact properties. Keys are not case-sensitive, and spaces count as underscores (`Goal Item:` = `goal_item:`).
- **Free text:** every line that is not a known key. It becomes the entity's description, or the walkthrough for a sequence. The AI reads it as design intent.
- **`@ID`:** links to another entity inside free text. The link is checked like any other reference.
- **`key: |`:** a multi-line value. Every following line indented deeper than the key belongs to it. Use this for scripts.
- **Markdown (`.md`) format:** You can also write (or upload via **Load .md**) blueprints as clean Markdown documents using headings (`## Scene: LAMP_ROOM — Lamp Room`, `## World`, `### Rule: ID — Condition`), bullet/bold keys (`- **in**: \`LAMP_ROOM\``), and fenced ```` ```python ```` code blocks instead of `key: |`. See [Blueprint Syntax Reference](world-builder-syntax.md) for details.

---

## 4. The three control levels

| Write | Meaning | After generation |
| :--- | :--- | :--- |
| `code: 4711` | **Fixed.** This exact value. | Written back, even if the AI changed it. |
| `code: ~4711` | **Hint.** A suggestion. | The AI's value stays. |
| `code: ?` or no line at all | **Open.** The AI decides. | The AI's value stays. |

The same works for names: `[Scene: CELL] ?` lets the AI name the scene, and `[NPC: KEEPER] ~Haldor` only suggests the name.

**Rule of thumb:**
- **Fix** whatever a puzzle or the plot depends on: codes, key items, guards, switch states, chapter goals, scripts.
- **Hint or leave open** everything else: descriptions, minor characters, stats, decoration.

A world that is completely fixed feels stiff. A puzzle that is left open may come out broken.

---

## 5. Building in layers

The examples in this section extend the quick-start adventure step by step.

### Layer 1: chapters with real goals

Without a goal, the Game Master decides when a chapter is over. With a **hard goal**, the engine completes the chapter the moment the goal is met:

```text
[Sequence: 1] The Dark Tower
The lamp has gone out and the keeper is missing.
goal_scene: LAMP_ROOM
end: The apprentice reaches the lamp room.
xp: 100
```

Available goals:
- `goal_item`: the player holds the item.
- `goal_scene`: the player is in the scene.
- `defeat`: the NPC is defeated.
- `guard`: any expression is true, e.g. `tw.flags.get('LAMP_LIT')`.

All the goals you give must be met.

> **Pitfall:** a goal that is already true when the chapter starts completes it at once. Choose items that only become obtainable in this chapter, and scenes the player has not reached yet.

**What the Game Master knows.** The Game Master never reads your story text or the `[World]` `plot`. It gets the `premise` (the setting frame: world, era, tone, starting situation and goal, no twists), the titles of the chapters already finished, and the **active** chapter: its title, description, walkthrough and secret `brief`. So a secret belongs in the `brief` of the chapter where it matters; a twist that comes out in chapter 3 goes into chapter 3's brief, not into the premise:

```text
[World]
premise: A storm-cut lighthouse coast. {hero}, the keeper's apprentice, must relight the lamp before the fleet returns.

[Sequence: 3] The Keeper's Secret
brief: The keeper staged his own disappearance; he hides in the cellar and sabotaged the lamp.
end: The apprentice confronts the keeper.
```

Without a premise the Game Master falls back to the plot (with every twist); the validator warns about it. Details: [What the Game Master knows](specs/gm_context.md).

### Layer 2: the entities that matter

Declare the places, people and things your plot depends on. Put them right after the chapter where they first appear:

```text
[Scene: TOWER_BASE] Tower Base
Wet stone stairs, a smashed oil lantern.

[Scene: LAMP_ROOM] Lamp Room

[NPC: KEEPER] Old Haldor
in: LAMP_ROOM
hidden: yes
reveal_guard: tw.player.has_item('OIL_CAN')
Unconscious, a bruise on his temple.

[Item: OIL_CAN] Can of Lamp Oil
in: TOWER_BASE
```

### Layer 3: puzzles the engine can check

Lock things and fix the solution. The clues go in readables:

```text
[Exit: TOWER_BASE -> LAMP_ROOM] an iron trapdoor
code: 1857

[Readable: BUILDERS_PLAQUE] Builder's Plaque
in: TOWER_BASE
text: Raised against the sea in the year the great storm took the old light.

[Readable: HARBOR_CHRONICLE] Harbor Chronicle
in: TOWER_BASE
text: The great storm of 1857 swept the old wooden light into the bay.
```

Setting a `code`, `key_item`, `rule` or `guard` automatically makes the exit locked.

### Layer 4: rules and scripts

Prefer hard rules: a `guard`, a required item, a choice dialog or a hook such as `on_receive_item` is checked by code and cannot be missed or fired by mistake.

**Soft rules** are the last resort for a social solution that none of these can express. The Game Master judges the condition, the engine runs the script. Always give them a `guard` and `max: 1`:

```text
[Sequence: 2] The Saboteur
The apprentice finds out who put out the light, and why.
defeat: SMUGGLER
  [Rule: KEEPER_CONFESSES] The apprentice shows Haldor the smuggler's IOU.
  guard: tw.player.has_item('SMUGGLER_IOU')
  script: tw.flags.set('SMUGGLER_EXPOSED')
  text: Haldor stares at the paper and finally talks.
  max: 1
```

**Scripts** react to game events. A `[Script]` at the start of a line runs for the whole adventure. Indent it under a sequence to make it run only during that chapter:

```text
[Script: STORM_CLOCK] The storm closes in
trigger: on_turn_end
code: |
  turns = tw.vars.get('storm_turns', 0) + 1
  tw.vars.set('storm_turns', turns)
  if turns == 20:
      tw.story.narrate("Thunder. The refugee ship is almost at the reef.")
```

**Scene helpers** keep a place's logic with the place. Only `def` statements and constants go in, and every script can call them, wherever the player is. They are the natural home for the scene's dialog handlers:

```text
[Scene: CRYPT] The Crypt
helpers: |
  def crypt_curse():
      tw.player.damage(8)
      tw.vars.set('crypt_cursed', True)
on_enter: |
  if not tw.vars.get('crypt_cursed'):
      crypt_curse()
```

**Sequence helpers** do the same for a chapter, when the logic is spread over several places. Like scene helpers they can be called from every script, whichever chapter is active:

```text
[Sequence: 3] The Trial
helpers: |
  def trial_answer(correct):
      if correct:
          tw.vars.set('trial_score', tw.vars.get('trial_score', 0) + 1)
  [Rule: RIGHT_ANSWER] The player answers the judges' question correctly.
  script: trial_answer(True)
```

Scripts need the **Event Scripts Engine** switched on in the generator settings.

---

## 6. Recipes

Every recipe passes the pre-flight check without errors. Copy them and change the IDs. The recipes are excerpts, so they refer to scenes and items they don't declare (`CABIN`, `QUAY`, ...). Such references only cause a warning: declare those entities in your blueprint, or let the AI create them.

### Clue-based code lock on a container

```text
[Container: SEA_CHEST] Captain's Sea Chest
in: CABIN
code: 2203
contains: SALVAGE_RECEIPT
The lid is engraved with a tide symbol.

[Readable: TIDE_TABLE] Tide Table
in: CABIN
text: Ships were lost on the first spring tide after the equinox.

[Readable: HARBOR_LOG] Harbor Log
in: OFFICE
text: Spring tides this season: 7 March, 22 March, 6 April.
```

### An NPC hands over an item only with evidence

```text
[NPC: CLERK] Tobin the Clerk
in: QUAY
inventory: OFFICE_KEY
Grieving; his brother drowned in the second wreck.

[Sequence: 1] The Sealed Office
goal_item: OFFICE_KEY
  [Rule: CLERK_TRUST] The player confronts Tobin with his brother's name on the manifest.
  guard: tw.player.has_item('WRECK_MANIFEST')
  script: tw.npcs.get('CLERK').give_to_player('OFFICE_KEY')
  max: 1
```

### A quest item that cannot be given away

Mark the items the story cannot do without with `quest: yes`. The player can never hand them to an NPC or companion (`/give_items`, typed "give X to Y", the companion page), and the Game Master cannot take them away, so nobody can break the story by trading the MacGuffin to a random merchant. In the inventory and in the scene they carry a gold frame and a *Quest* tag. A real hand-in runs through a script:

```text
[Item: SEALED_LETTER] Sealed letter
in: HARBOR
quest: yes
The duke's seal, unbroken.

[NPC: MAYOR] Mayor Ilse Varn
in: TOWN_HALL
on_interact: |
  if tw.player.has_item('SEALED_LETTER'):
      tw.player.transfer_item('SEALED_LETTER', 'MAYOR')
      tw.story.narrate('Ilse breaks the seal and goes pale.')
```

### A lever that opens a door

Switch outcomes can set flags but cannot unlock exits directly, so the exit checks the flag:

```text
[Switch: FLOODGATE_LEVER] Floodgate Lever
in: PUMP_ROOM
states: DOWN=Lowered, UP=Raised
initial: DOWN
transition: DOWN -> UP | item: CRANK_HANDLE | fail: The socket is empty. A handle is missing.
outcome: UP -> flag: FLOODGATE_OPEN

[Exit: PUMP_ROOM -> SLUICE] the floodgate
guard: tw.flags.get('FLOODGATE_OPEN')
lock: The floodgate is shut. Water roars behind it.
```

`DOWN` and `UP` are the state IDs: transitions, outcomes and scripts use them (`tw.switch('FLOODGATE_LEVER').is_state('UP')`). The text after `=` is what the player sees ("Raised"). It is optional and at most 20 characters; without it the ID is shown. IDs may use letters, digits, `_` and `-`, up to 15 characters.

### A switch the player carries

Switches are fixed by default. With `portable: yes` the player can take one and still flip it from the inventory (context menu *Switch / Flip*). A carried switch also works as a key item for other transitions:

```text
[Switch: TV] Old TV
in: LIVING_ROOM
states: OFF, ON
transition: OFF -> ON | item: REMOTE | fail: There is no button on the set. You need the remote.

[Switch: REMOTE] TV Remote
in: LIVING_ROOM
portable: yes
states: OFF, ON
```

### Switch states on any item type

Every item type except `CONSTRUCTABLE` recipes can carry switch states by setting `type:` explicitly alongside `states:` (in the editor, open **Advanced properties → Switch states** on the item's General tab; switch scripts live on its **Triggers** tab). Clicking a portable item still takes it; right-clicking it in the scene, backpack or equipment slot offers **Switch / Flip**.

```text
[Item: LANTERN] Brass Lantern
type: TOOL
in: LIVING_ROOM
states: UNLIT=Unlit, LIT=Lit
initial: UNLIT
```

### Guarding item actions by condition

Any non-`CONSTRUCTABLE` item can block `equip`, `unequip`, `use`, `pickup`, `drop` or `transfer` until a sandboxed Python condition holds (in the editor, open **Advanced properties → Action guards**). Scripts always bypass action guards.

```text
[Item: IRON_HANDCUFFS] Iron Handcuffs
type: WEARABLE
in: CELL
slots: Hands
states: LOCKED=Locked, UNLOCKED=Unlocked
initial: LOCKED
transition: LOCKED -> UNLOCKED | item: SHACKLE_KEY | fail: The cuffs are locked tight.
action_guard: unequip | tw.switches.get('IRON_HANDCUFFS') == 'UNLOCKED' | fail: You cannot slip the locked handcuffs off.
action_guard: drop | not tw.player.has_equipped('IRON_HANDCUFFS') | fail: Unlock and remove the handcuffs first.
```

### Tagging items for scripts and filters

Any item (including recipes) accepts up to 12 lower-case tags (spaces become hyphens). Tags are never sent to the Game Master by default, so they add no token cost.

```text
[Item: STALE_LOAF] Stale Bread Loaf
type: CONSUMABLE
in: CELL
tags: food, stale bread
heal: 5
```

### Item resources (charges, fuel, ammo, durability)

Any non-`CONSTRUCTABLE` item can carry one resource pool. Multi-use consumables stay in the backpack until empty; a weapon attack spends its cost only when stamina/mana suffice too; non-initial switch flips spend `cost_per_use` while returning to the initial state is free.

```text
[Item: BRASS_LANTERN] Brass Lantern
in: CELL
type: TOOL
resource: Oil: 3/5 | cost: 1 | empty: The lantern sputters out of oil.
on_depleted_text: Your lantern finally runs dry.
```

### Item stacks (coins, arrows, potions)

One item with a quantity, spread over several places. Picking up coins anywhere adds to the same
stack, and scripts ask for it by the one ID.

```text
[Item: COINS] Coin
in: CELL
type: PICKABLE
stack: 5 | max: 99 | at: CELLAR 7 | at: CHEST 20 hidden
on_stack_added_text: The coins clink.
on_stack_empty: tw.vars.set('broke', True)
```

### A bed, and an hourglass that turns time back

The player picks a time at the item. A negative time moves only the clock: what happened stays, but
people, shops and timed scripts follow the new hour.

```text
[World] The Last Inn
rest_command: no
rest_recovery: hp 8, stamina 15

[Bed: INN_BED] Creaky Bed
in: INN_ROOM
option: Sleep for 6 hours | 6h
option: Sleep until morning | until morning
free_time: 30m .. 12h

[TimeSkip: HOURGLASS] Cracked Hourglass
in: CELLAR
portable: yes
option: Turn it over | -2h
option: Smash the upper bulb | back to 20:00
resource: Sand: 2/2 | cost: 1 | empty: The sand is gone.

[Script: NIGHTMARE] A bad dream
trigger: on_rest
target: INN_BED
code: |
  if rest["minutes"] >= 360:
      tw.story.narrate("You dreamt of the cellar again.")
```

### A hidden item revealed by searching

```text
[Item: SMUGGLER_IOU] Crumpled IOU
in: LAMP_ROOM
hidden: yes
reveal: The player searches the keeper's coat.
```

### Something only a script may reveal

```text
[Scene: PAD_ROOM] Teleporter Room
A raised metal platform hums next to a control console.

[NPC: STOWAWAY] Bewildered Stowaway
in: PAD_ROOM
position: standing on the raised metal platform
hidden: yes

[Item: PAD_CONSOLE] Teleporter Console
in: PAD_ROOM
type: STATIC
on_use: |
  tw.npcs.reveal('STOWAWAY')
  tw.story.narrate('With a pop, a bewildered stowaway materializes on the platform.')
```

Hidden NPCs are never discovered by the Game Master, so the stowaway needs no extra key: without a `reveal_guard` only the console script brings it in. A hidden item, by contrast, would turn up when the player searches the scene; give it `reveal: script` to keep it for scripts only.

### An ally who turns hostile after the twist

```text
[NPC: INES] Harbormaster Ines
in: QUAY
hp: 60
attack_guard: tw.flags.get('INES_EXPOSED')
on_defeat: tw.flags.set('INES_STOPPED')
```

Set the flag `INES_EXPOSED` in a rule, dialog or script when the twist happens. From that moment, Ines attacks.

### A gang that fights together, next to a bystander

```text
[NPC: VAREK] Varek the Bandit Chief
in: ROAD
group: bandits
attack: on_sight

[NPC: GRIM] Grim
in: ROAD
group: bandits

[NPC: MIRA] Mira the Peddler
in: ROAD
```

Varek attacks on sight and Grim joins him, because they share the combat group `BANDITS`. Mira has no group, so she is a bystander: the battle dialog lists her apart from the enemies, and she only fights if the player attacks her. Use `assist: anyone` for an NPC who joins every fight in its scene (a guard dog) and `assist: never` for a group member who stays out until attacked. To make the gang turn on one of its own after a twist, move him out of the group in a script: `tw.npcs.set_combat_group('GRIM', '')`.

### A companion who travels with the hero, and a solo passage

```text
[NPC: LARA] Lara the Thief
in: GATE
character: cynical, observant, quiet on her feet
companion: yes
in_party: yes
tactics: support

[Exit: GATE -> VENT] a narrow air vent
solo: yes

[Sequence: 3] Alone in the Tower
companions: no
```

Lara starts in the party and follows the protagonist into every scene. She waits at the gate when the protagonist crawls through the vent, and she stays behind in every scene the protagonist leaves during chapter 3. Once the protagonist returns to her, she follows again.

### A companion who joins for a price

```text
[Item: RUM] Bottle of dark rum
in: CELLAR

[NPC: GRULL] Grull the Sellsword
in: TAVERN
companion: yes
recruit: item
recruit_item: RUM
recruit_hint: Nobody hires me sober. Bring me a bottle.
on_recruit_text: Grull uncorks the rum, takes a long pull and grabs his axe.
on_recruit_fail_text: Grull sniffs it and pushes it back. "That's not drink, friend."
```

Grull's card gets a softly glowing companion frame and an *Ally?* tag, and his context menu offers **Recruit**. The dialog shows his hint and lets the player offer one item: the rum makes him join (he keeps the bottle); anything else runs the failure text and stays in the inventory. With `recruit: instant` he joins at once; without `recruit` only a script recruits him (`tw.party.recruit('GRULL')`).

### Waking up at the camp instead of dying

```text
[World]
at_zero_hp: respawn
respawn_hp: 30%

[Scene: CAMP] The Ranger Camp
respawn: yes

[Sequence: 5] The Dragon's Lair
respawn: no

[Script: FEE] The healer's fee
trigger: on_respawn
code: tw.player.add_xp(-10 * tw.game.respawns)
```

A protagonist who falls to 0 HP wakes up at the ranger camp (once reached; before that at the start scene) with 30 % of their max HP, and every knockout costs a little more EXP. Only in the dragon's lair is 0 HP still the end. Scripted defeats (`lose_guard`, `tw.game.game_over()`) always end the adventure.

### An NPC whose mood changes with the player's behavior

```text
[NPC: CLERK] Tobin the Clerk
in: QUAY
character: Grieving, polite, talkative

[Sequence: 1] The Sealed Office
  [Rule: CLERK_INSULTED] The player mocks Tobin's dead brother.
  script: tw.npcs.set_character('CLERK', 'Bitter and hostile toward the player; answers in one cold sentence')
  max: 1
```

The GM reads `character` on every turn, so from then on Tobin talks like a bitter man, in this game only. Use `tw.npcs.add_trait('CLERK', 'drunk')` / `remove_trait(...)` for a single trait, or `set_goal(...)` to change what the NPC wants. The change affects dialogue, not combat: pair it with `attack_guard` (see above) if the NPC should also fight.

### An innkeeper who remembers the hero

```text
[NPC: BRAN] Bran the Innkeeper
in: INN
character: Gruff, fair, never forgets a debt
memory: 4
```

Bran keeps up to four short facts about the protagonist: the name once it was told, the room that is still unpaid, the insult from yesterday. When the hero comes back after three scenes, he greets them by name and asks for his money. Strangers without `memory` only know what happens in the current scene and never use the hero's name before they hear it. Leave `memory` off for enemies and extras: every slot costs prompt tokens while the character is present.

### A baker with a working day

```text
[Scene: BAKERY] The Bakery
[Scene: TAVERN] The Tavern
[Scene: MARA_HOME] Mara's Cottage

[NPC: MARA] Mara the Baker
in: MARA_HOME
routine: 05:00-14:00 = BAKERY | kneading dough | at: the oven | wears: a floury apron
routine: 19:00-22:00 = TAVERN | drinking with friends
stay_while_engaged: yes
```

Mara is in the bakery until two, in the tavern in the evening and at home the rest of the time. Whoever stands in the bakery at 14:00 sees her take off the apron and go; whoever is talking to her keeps her there (`stay_while_engaged`). Someone who knows Mara can tell the hero where she usually is at this hour. Give her own scene (`in`) to the hours without a line, and put `routines_paused: yes` on a chapter in which everybody has to stay put. See [NPC daily routines](world-builder-syntax.md#npc-daily-routines).

### Wolves that come back every night

```text
[Scene: RIVER_ROAD] The River Road
spawn: WOLF x2 | hours: 22:00-05:00 | respawn: 1d | at: between the willows

[NPC: WOLF] Grey Wolf
in: RIVER_ROAD
type: ANIMAL
hp: 12
pool: yes
```

`WOLF` is a template and never stands on the road itself. At night two copies lurk between the willows, at dawn they slink away, and a defeated one is replaced a day later. Without `pool: yes` the original would stand there as well. See [Pool NPCs](world-builder-syntax.md#pool-npcs) and [Scene spawners](world-builder-syntax.md#scene-spawners).

### A shop with opening hours

```text
[Scene: MARKET] The Market Square
[Scene: SHOP] The Curio Shop
[Scene: ATTIC] The Attic

[NPC: ODO] Odo the Dealer
in: ATTIC
routine: 09:00-18:00 = SHOP | dusting the shelves

[Exit: MARKET <-> SHOP] a door with a brass bell
open_hours: 09:00-18:00
open_with: ODO
closed_text: The blinds are drawn.

[Exit: SHOP <-> ATTIC] a creaking stair
```

The shop opens at nine. Before that the player reads "The blinds are drawn. It opens at 09:00." and can come back later or wait. If Odo is lured away, the shop is closed as well (`open_with`). Whoever is still inside in the evening can always leave. For a night with an exception use `tw.exits.set_access('MARKET', 'SHOP', 'open')`. Mention the hours somewhere in the world, and never let the only way forward depend on an hour nobody knows. See [Opening hours](world-builder-syntax.md#opening-hours).

### Two guards the hero can overhear

```text
[World]
npc_chatter: normal
gossip: yes

[NPC: GERD] Gerd
in: GATE
character: Bored, talks too much
relation: HANNO = colleague | shares night shifts with him
topic: the cellar door | with: HANNO | convey: the cellar door stays unlocked after midnight | id: cellar_door

[NPC: HANNO] Hanno
in: GATE
relation: GERD = colleague
memory: 2

[Script: CELLAR_CLUE]
trigger: on_conversation_heard
target: cellar_door
code: tw.flags.set('knows_cellar', True)
```

With `npc_chatter: normal` Gerd and Hanno talk with each other now and then while the hero lingers at the gate; with `/listen` they do so right away. Their first talk is about the cellar door: the narration has to get the clue across, it is stored as a world memory, and the script sets a flag the cellar exit can be guarded on. With `gossip: yes` Hanno passes what he remembers about the hero to Gerd, his colleague. See [NPC conversations](world-builder-syntax.md#npc-conversations).

### A guard with a real weapon and armor (no items needed)

```text
[NPC: CAPTAIN] Captain Varga
in: QUAY
hp: 70
str: 15
dex: 12
ac: 17
main_attack: Sabre | 1d8+1 | melee | str
special_chance: 25
```

`main_attack` replaces the old way of equipping a weapon item on the NPC, and `ac` replaces the armor item. The NPC's stats feed its attack and special rolls; `ac` is what the protagonist must roll to hit it.

### A talent that opens a puzzle

```text
[Protagonist] Mira
  [Talent: MIND_READING] Mind Reading
  Hear what a person really thinks for a moment.
  target: npc
  cost: mana 10
  gm: Reveal the target's true thoughts in one italic sentence.
  on_use: |
    if talent['target_id'] == 'CLERK':
        tw.flags.set('CLERK_SECRET_KNOWN')
        tw.story.direct('Tobin is thinking about the ledger hidden behind the stove.')
```

The engine pays the cost and runs `on_use` deterministically; the Game Master then narrates the moment. Gate later content on the flag (`guard: tw.flags.get('CLERK_SECRET_KNOWN')`) so the talent becomes a real solution path.

### Several heroes to choose from

```text
[World]
hero_tags: thief, scholar
library_heroes: yes
hero_attributes: 3-18
hero_hp: 60-120

[Protagonist] Mara Voss
role: Smuggler
tags: smuggler
teaser: Knows every canal of the drowned city.

inventory: LANTERN

[Hero: QUILL] Quill
role: Cat burglar
tags: thief
dex: 16
inventory: LANTERN, LOCKPICK

[Hero: INES] Ines
role: Archivist
tags: scholar
int: 17
inventory: LANTERN, CIPHER_BOOK
```

Several heroes switch the session start to a selection screen (`hero_selection: choose` is implied). Each hero starts with its own items, stats and abilities; `LANTERN`, `LOCKPICK` and `CIPHER_BOOK` are normal `[Item]` blocks, and the items of the heroes not chosen leave the game at session start. Write plot and chapter texts with `{hero}` instead of a name, and give each hero a real path: a locked door that `LOCKPICK` opens can also have a cipher the scholar reads, checked in scripts with `tw.player.has_tag('scholar')`. `library_heroes: yes` (the same as `hero_sources: both`) also lets players bring their own characters or create one at the start, clamped to the `hero_*` limits; `hero_sources: own` offers only those, and the `[Protagonist]` and `[Hero]` blocks are then not offered to players.

### An NPC who leaves the story

```text
[NPC: DOG_BUSTER] Buster
in: BACKYARD
type: ANIMAL

[Sequence: 1] The Backyard
  [Rule: CAT_APPEARS] A cat shows up in the backyard.
  script: |
    tw.npcs.hide('DOG_BUSTER')
    tw.objects.reveal('MEATY_BONE')
    tw.story.narrate('Buster bolts after the cat and vanishes through the hedge.')
  max: 1
```

`tw.npcs.hide(id)` takes the NPC out of the story: it disappears from the scene and cannot be talked to, fought or targeted. `tw.npcs.reveal(id)` brings it back where it stands; move it first with `tw.npcs.move(id, scene_id)` to make it reappear elsewhere. A hidden NPC without a `reveal:` condition can still be found again when the player searches its scene; add `reveal: script` if only a script may bring it back.

### A route that locks when a chapter starts

```text
[Sequence: 4] The Client
on_start: tw.exits.lock('LIGHTHOUSE_BASE', 'LAMP_ROOM')
defeat: INES
```

### A crafted item

Crafting needs two parts: the item that gets made, and a **recipe** (item type `CONSTRUCTABLE`) that says what to combine. The recipe itself never appears in the game. The crafted item is a regular item of any type: a weapon, a readable, a switch, and so on.

```text
[Item: ANTIDOTE] Antidote
in: LAB
type: CONSUMABLE
heal: 30

[Recipe: ANTIDOTE_RECIPE] Antidote recipe
combine: NIGHTSHADE_ROOT + SILVER_SALT + MORTAR
keep: MORTAR
results: ANTIDOTE
craft_guard: tw.player.has_item('ALCHEMIST_NOTES')
on_craft_fail_text: You don't know the proportions yet.
```

- `[Recipe: ID]` is short for `[Item: ID]` with `type: CONSTRUCTABLE`. `combine:` and `results:` also imply that type.
- `combine:` lists **all** ingredients (at least 2).
- `results:` lists the item(s) the recipe produces (at least 1). Results start **hidden** automatically, so you don't need `hidden: yes`.
- `keep:` lists ingredients that are not used up, such as tools. Every other ingredient is consumed.
- Results usually have no `reveal:`, so crafting is the only way to get them. If a result also has a `reveal:` (or another item `reveals:` it), it can turn up that way too. A recipe can't be crafted again once all of its results are visible.

Players can craft in two ways:

- **Combine workbench (deterministic):** the *Combine* entry in the context menu of any inventory or scene item opens a workbench in the story feed. The player puts items on it and presses *Combine* (the `/craft A | B` command). It succeeds only when the chosen items are **exactly** the ingredients of a recipe that still has hidden results, and all of them are carried or in the current scene. A wrong or extra item fails without using anything up. No GM call is involved.
- **Chat (GM-judged):** the player describes the attempt (*"I mix the root with the salt"*) or uses `/combine`. The GM decides whether it is a combine attempt; the engine still enforces the ingredient rules.

Both ways run the `craft_guard` and the craft success and failure scripts. An `on_craft_success_text` replaces the default *"You combine … to create …!"* message, and an `on_craft_fail_text` replaces the default message when the `craft_guard` blocks. The result items go into the inventory when all ingredients were carried, otherwise they appear in the current scene. The workbench offers every item, so it never gives away which items are ingredients.

### A doom clock with a loss condition

```text
[World]
lose: The ship hits the reef.
lose_guard: tw.vars.get('storm_turns', 0) >= 30
```

Combine this with the `STORM_CLOCK` script from Layer 4.

### Sidequest and award

```text
[Sidequest: LOST_CAT] The Keeper's Cat
goal: Bring Whiskers back to the tower.
goal_item: WHISKERS
chapter: 2
xp: 50

[Award: NO_BLOOD] Peacekeeper
tier: gold
requires: Finish the adventure without defeating anyone.
guard: not tw.vars.get('anyone_defeated', False)
```

`chapter: 2` ties the quest to chapter 2: the Game Master only sees it from then on. Without it, quests and awards count for the whole adventure.

---

### Scene audio

Declare the tracks of the audio library with `[Audio: ID] Name` and let scenes pick one with `audio: ID`. The `prompt` describes the sound, not the place: genre, lead instruments, tempo, mood. Instrumental only; audio models block artist names and lyrics. Scenes that share a track keep it playing when the player walks between them; a scene without `audio` fades the audio out.

```text
[Audio: HARBOR_THEME] Harbor Theme
prompt: Melancholic folk, solo fiddle over soft harp, 75 bpm. Seamless loop: no intro, no fade-out ending.

[Audio: CRYPT_DRONE] Crypt Drone
prompt: Dark ambient drone, low cello, dripping water, 60 bpm. Seamless loop: no intro, no fade-out ending.

[Scene: PIER] The Pier
audio: HARBOR_THEME

[Scene: FISH_MARKET] Fish Market
audio: HARBOR_THEME

[Scene: CRYPT] The Crypt
audio: CRYPT_DRONE
```

The generator only stores the prompts. Render the tracks in the editor's **Audio** tab (or upload your own); its **AI Prompt** button writes a prompt from the tone and a reference scene and always adds the loop instruction.

### Cut-scenes

A cut-scene opens a chapter like a short film: a few slides, each a picture with one or two sentences the narrator reads. Write one line per slide; a line starting with `+` adds a passage to the slide above it (for example a short exchange shown over the same picture); `image N:` describes slide N's picture (otherwise it is drawn from the slide's text), and `style:` gives the cut-scene its own look, for example a comic or watercolor cut-scene in a painterly fantasy adventure. Link it from the chapter with `cutscene:`, or make it the adventure's opening, victory, or defeat cut-scene with `intro_cutscene:`, `win_cutscene:`, or `game_over_cutscene:` in `[World]` (shown right after a session starts, or before the victory / game-over card).

```text
[Cutscene: INTRO] The Crimson Debt
style: loose watercolor
The village of Ashford burns inside a ring of black fire.
On the hill, a shadow wolf waits for its debtor.
+ "You owe me a life," it whispers.
image 2: a black wolf made of smoke on a moonlit hill

[Sequence: 1] The Debt
cutscene: INTRO
```

Keep slides short and free of solutions: they are shown, not played. Players skip a passage by holding Space or the mouse button. A script shows a cut-scene at any other moment with `tw.cutscene.play("INTRO")`. Without `[Cutscene]` tags the World-Builder may still write up to three cut-scenes for important chapter starts; edit or delete them on the editor's **Cut-scenes** page.

### Regions for a large world

Every adventure has at least one region: without `[Section]` tags it gets a default region named after the adventure, and players see no world map. A world with many scenes reads better in several regions: each region gets its own scene map in the editor, and from two regions on a world map shows how they connect. Declare them with `[Section: ID] Label`, place them with `position: x, y` (percent of the world map) and put scenes in with `section: ID` (a scene without it goes into the first built region). A region you only plan for later is `status: planned`; it has no scenes yet, players never see it, and `links` notes the planned routes.

```text
[Section: HARBOR_TOWN] Harbor Town
position: 20, 65
A fishing port under a broken lighthouse.

[Section: GLOOM_PEAKS] Gloom Peaks
status: planned
brief: Dwarven ruins above the tree line, cold, few NPCs.
links: HARBOR_TOWN 8h

[Scene: PIER] The Pier
section: HARBOR_TOWN

[Scene: LIGHTHOUSE] The Lighthouse
section: HARBOR_TOWN
```

Regions gate nothing: a route between two regions is an ordinary exit between their scenes, with the usual locks. Manage regions later on the editor's **Regions** page and filter the **Map** by region. To grow a small adventure into a campaign, rename its default region there and add new ones next to it; the last built region cannot be deleted, and the scenes of a deleted region move to the first remaining built one.

**Region scripts** react when the player crosses a region border: a script with `trigger: on_enter_section` (or `on_leave_section`) and the region's ID as `target` runs once per crossing, e.g. to change the music, start a chapter or warn about the cold. A side quest can name the region where it continues with `region: ID`.

**Events on the road** belong in the exit's `on_use` script, which runs when the player takes the way (also during fast travel, where any message it writes stops the trip at that place):

```text
[Exit: HARBOR_SQUARE -> PASS_FOOT] the mountain road
travel: 8h
on_use: |
  if tw.dice.random() < 0.3:
      tw.time.advance('2h')
      tw.story.narrate("A rockslide blocks the road. Finding a way around costs two hours.")
```

On the world map (Map and Regions pages), **Map images** paints the map from the regions and their positions, with an editable prompt and, if you like, the adventure's image style and tone; you can also upload your own image or download it. A large map is built from several images: add tiles to the right or below (up to 6 x 6); each tile's prompt names the regions on it. The map is the background of the editor's and the players' world map (no lettering; the names are drawn on top); zoom with the mouse wheel or the buttons and drag the map to move it. **Connect regions** draws a new route: between two built regions it creates an exit between a scene of each, with a planned region it plans a route. Click a route's time chip to change its travel time (or estimate it from the map distance). The Map page and the players' map open on the world map; a click on a region shows its scenes. On the editor's scene map, exits into another region are drawn blue and dashed; hovering such an exit names the region it leads into, and hovering a scene names its region. A planned region does not have to be written by hand. **Generate adventure** builds one connected world in a single region (the page says so); more regions are added afterwards in the World-Editor. On the **Regions** page, **Plan regions** proposes new planned regions with a brief each, derived from the adventure's plot, and **Generate** under a region's description or brief writes that field from the plot, the region's other fields, its routes, its scenes and the other regions (into the draft, so you review and save it); the scenes of the selected region are shown as tiles below its fields (a click opens the scene); **Build region...** then opens the Region Builder for one planned region: name, description and region idea, which parts of your world the World-Builder reads (other regions, chapters with walkthroughs, quests, plot, world rules, characters, scenes, items; all on by default, each shows its estimated token cost), and the region's size (Simple: small, medium or large; Advanced: every count, event scripts, strictness and the detail of each context part). **Build region** creates the scenes with characters, items, exits to its neighbours and fast travel points in the background; the builder remembers the settings for the next build of that region. **Images & voices** draws pictures for the new scenes, characters and items in the adventure's image style and gives the new characters voices; **Validate & fix afterwards** checks the region and applies one AI fix per problem it introduced. A region the builder built can be taken out again with **Discard region...** on the Regions page: its scenes, characters, items, exits, quests, awards, chapters and scripts are removed and it becomes a planned region you can rebuild (players who already took it in keep their copy). A generated id that already exists in the adventure is renamed (`KEY` becomes `KEY_2`, with every reference inside the region) and listed in the region's notes. Players who started the adventure earlier are offered the new region when they open their session. While regions are still planned, finishing the last chapter does not end the adventure: players get a *To be continued* notice and keep exploring (a win guard or `tw.game.win()` still ends it).

### A blueprint for one region

The Region Builder's **Region idea** accepts the same blueprint syntax, in *region mode*: the blueprint describes only the new region and is checked against the adventure that already exists.

```text
Frozen dwarven ruins above the harbor. The surveyor's trail ends at a collapsed gatehouse.

[Scene: GP_GATEHOUSE] Ruined Gatehouse
fast_travel: yes
Ice-crusted gate, a broken winch.

[Exit: HARBOR_SQUARE -> GP_GATEHOUSE] the mountain road
travel: 8h

[NPC: GP_HERMIT] Old Brann
in: GP_GATEHOUSE
~ Knows where the surveyor went, but wants the drowned bell first.

[Sequence: 1] Into the peaks
goal_scene: GP_GATEHOUSE
```

- Text before the first tag is the region's brief; the blocks pin scenes, characters, items, exits, chapters, scripts, side quests and awards.
- Ids that already exist may be **referenced** (an exit from `HARBOR_SQUARE`, an existing key item, a quest requirement) but never declared again; a block such as `[NPC: HARBORMASTER]` for an existing character is an error. The builder only adds content.
- An exit must touch at least one new scene. An exit to a scene outside the region's linked regions works, but you get a note.
- Scenes belong to the region being built; `section:` naming another region is an error.
- `[World]`, `[Protagonist]` and `[Audio]` are global and ignored; `[Section]` too, because the region is edited in the builder's Region card.
- Chapters are numbered from 1 within the region and follow the existing chapters after the build.

The builder checks the blueprint while you type: the Region idea card lists its errors and notes, and **Build region** stays disabled while there are errors.

### Long journeys and fast travel

A way between distant places can cost in-game time: `travel` on an exit moves the clock when the player uses it. Mark central places with `fast_travel: yes`; once the player has been there, the map offers to travel back from anywhere (the route is walked with all its events and travel time). A waystone that must be activated first uses `fast_travel_unlock: script` and a script that unlocks it.

```text
[Scene: HARBOR_SQUARE] Harbor Square
fast_travel: yes

[Scene: WAYSTONE] Old Waystone
fast_travel: yes
fast_travel_unlock: script

[Item: RUNE_STONE] Rune Stone
type: switch
on_interact: tw.game.unlock_fast_travel('WAYSTONE')

[Exit: HARBOR_SQUARE -> WAYSTONE] the mountain road
travel: 8h
travel_label: a day's march uphill

[Sequence: 3] The Siege
fast_travel: no
```

### Procedural Dynamic Zones (`[Exit: FROM -> ZONE]`) & Pre-Mapped Dynamic Scenes (`[DynamicScene: ID]`)

Combine author-designed map topology with on-demand AI generation in two complementary ways:

1. **Dynamic Exits (`[Exit: FROM -> ZONE]`)**: generate an uncharted multi-scene tree (`max_depth` 1–10) on first traversal.
2. **Pre-Mapped Dynamic Scenes (`[DynamicScene: ID]` or `[Scene: ID]` with `dynamic: yes`)**: you define the exact map connections (`Scene A <-> Dynamic Scene B <-> Dynamic Scene C`), locks, keys, and any pre-placed static NPCs or items. On first player entry, the scene is materialized in-place while preserving all authored exits and static entities. A pre-mapped Dynamic Scene can even have a dynamic exit attached to branch into an open procedural cluster afterward.

```text
[World]
dynamic_scene_images: simple
dynamic_npc_images: simple
dynamic_item_images: simple
dynamic_audio: inherit
dynamic_max_npcs: 2
dynamic_quotes: yes

[DynamicScene: FOREST_FORK] Whispering Trailhead
zone: whisper_woods
theme: Ancient pine clearing choked with ferns and mossy milestones
danger: low
cluster_consistency: yes

[Exit: HALL <-> FOREST_FORK] an overgrown stone stile

[Exit: FOREST_FORK -> IRON_MINES] Collapsed Mine Shaft
theme: Abandoned dwarven iron mine, flooded ore tracks, spider webs, decaying timber
max_depth: 3
danger: medium        # peaceful | low | medium | high | deadly | random
max_npcs: 2           # optional per-exit override (0..5)
audio: generate       # optional per-exit override: inherit | empty | generate
cul_de_sac: yes
cluster_consistency: yes # optional: keep scenes/NPCs/items consistent across the cluster (default yes)
instructions_scope: once # once (default) | first_scene | max_depth | all_scenes
instructions: |         # optional: freeform prompt or Blueprint blocks inside a fenced block
  Generate a loot chest in the first alcove holding an iron sword (1d+2 damage).
allowed_entities: hostile_npc, container, consumable, scenery
```

You can also write `[Exit: HALL -> ?]` and specify `zone: iron_mines`. The pre-flight check automatically skips missing-scene warnings for dynamic exit targets, and the engine assigns a deterministic `DYN_*` pseudo-name scene ID. When `cluster_consistency` is enabled (`yes` by default), the scene generator receives the adventure's global theme, the root dynamic exit theme, and all already-generated scenes, NPCs, and items in the same `zone_id` cluster. With `instructions_scope: once` (the default), freeform instructions run only on the first generated scene in a cluster and Blueprint blocks automatically skip entities that were already spawned (with optional per-block `depth: 1` or `depth: max` inside Blueprint instructions).

**Characters and items that must be there.** Instructions are suggestions; to make sure a character or item appears in a procedural zone, declare it as a normal `[NPC]` or `[Item]` with `in:` set to the zone's ID and pick the room with `depth:` (a number or `max` for the deepest room; without it, the first room). It appears exactly once per cluster, even when the zone's NPC or item limits are already reached, and the cluster's story is planned around it:

```text
[NPC: FOREMAN] Ghost Foreman
in: IRON_MINES
depth: max
type: BEING
A pale shade who still counts the carts.

[Container: ORE_CART] Overturned Ore Cart
in: IRON_MINES
depth: 2
contains: MINE_KEY

[Item: MINE_KEY] Rusty Lift Key
in: IRON_MINES
depth: 2
```

These entities do not exist before their room is generated, so do not make a quest or lock of the normal world depend on them; scripts can react to them in the zone's `on_after_generated` hook. In the editor they appear as the dynamic exit's **Placed NPCs & items**.

When the player enters a dynamic cluster, the engine first plans the whole cluster as a small in-game adventure (one LLM call): story arc, antagonist, key item, and for every room a label, a room-specific sub-theme and concrete generation instructions (which NPCs, items, puzzles, where the key lies and what it opens). Every room is then generated from its own brief, so the rooms follow one red thread instead of repeating the same theme and prompt. Your freeform `instructions` are the premise of this cluster adventure (e.g. `Alex fights through the dungeon to free Edgar from his cell; goblins captured him.`): the arc, antagonist, key item and climax are built around them. `instructions_scope` only limits where entities or loot named in the premise are spawned; the story always spans the whole cluster. The in-game debug inspector shows each room's brief.

## 7. Strict Adherence or Creative Expansion

Choose the builder mode below the Story Idea field:

- **Strict Adherence:** the AI keeps your chapters in their order and adds only what is needed to make the blueprint playable. Use it for designed twists and puzzle chains.
- **Creative Expansion:** your blueprint is the backbone. The AI may add chapters, scenes, characters and side content.

Fixed values are enforced in **both** modes.

---

## 8. Generating and checking

When you click **Generate**:

1. **Pre-flight check.** The blueprint is parsed and checked before any AI call.
   - **Errors** stop generation and are shown with their line number. Examples: invalid script syntax, `hp: lots`, an unknown `type`, a duplicate ID, a `[Rule]` before any sequence, a malformed `[Exit]`.
   - **Warnings** do not stop generation. Examples: a referenced but undeclared ID (the AI is told to create it with exactly that ID), more than 15 sequences, a readable over 500 characters.
2. **Generation.** The AI receives your premise and the blueprint and fills in everything that is open.
3. **Enforcement.** Every fixed value is written back. Scripts, rules, abilities, exits, sidequests and awards that the AI left out are re-created from your blueprint.

**Not re-created:** scenes, NPCs and items that the AI did not generate. Give every entity that matters a clear role in the free text, so that the AI creates it.

### Troubleshooting

| Problem | Cause and fix |
| :--- | :--- |
| "must be placed inside a sequence" | A `[Rule]` comes before the first `[Sequence]`. Move it below its chapter. |
| "Syntax error" in a script | Check the indentation under `key: \|`. The code must be indented deeper than the key. |
| A prose line turned into a chapter goal | Inside a sequence, a line starting with `Item:`, `Scene:`, `Condition:` or `Defeat:` is read as a goal (legacy syntax). Rephrase the line. |
| A chapter completes immediately | Its goal is already true at the start. See the pitfall in Layer 1. |
| A script does nothing in the game | The **Event Scripts Engine** is off in the generator settings. |
| The AI invented a different code | The code was written as a hint (`~`) or not at all. Fix it: `code: 4711`. |
| The generation failed or was cancelled | Click **Edit & retry** on the adventure's card in the portal. The **Generate adventure** page opens with your story idea and all settings. The failed adventure stays until you remove it. |
| The Story Idea is rejected as too long | The field holds at most 50,000 characters. Leave descriptions open and fix only what matters. |

---

## 9. Tips

- **Start small.** Write the chapter outline first and generate. Then fix only the parts that came out wrong.
- **Give explicit IDs** to everything that is referenced. `[NPC: TOBIN] Tobin` is safer than `[NPC: 1] Tobin`.
- **One fact per readable.** Put clues in different scenes, so the player has to combine them.
- **Write the solution into `walkthrough:`.** It becomes the Game Master's walkthrough and keeps hints consistent. Keep sequence descriptions focused on atmosphere and lore without spoiling puzzles.
- **Let the AI write the atmosphere.** Your free text should say *what matters*; the AI is good at *how it looks*.
- **Use the adventure-concept-creator skill.** Ask Claude to "create a TaleWeaver adventure about ...". The `taleweaver-adventure-concept-creator` skill writes complete blueprints with a twist and enforceable puzzles in this syntax.
