# Item Stacks

Status: implemented (follow-up to issue #308, idea from discussion #242).

Coins, arrows, bandages and potions come in numbers. An item can have a **quantity**: one item, one
ID, many pieces. The author may spread the pieces over scenes, containers and characters, the
player's pieces form one stack, and scripts ask for and change the quantity by the item's ID.

Scripting API: [scripting_engine.md](../scripting_engine.md#twobjects).

## Author data

`stack` is a property, not an item type, so a consumable or a key item can stack too. It lives in
`metadata_json["stack"]` of the item:

```json
{"quantity": 5, "max": 99, "places": [{"at": "CELLAR", "quantity": 7, "hidden": false}]}
```

| Field | Meaning |
| --- | --- |
| `quantity` | Pieces where the item itself is (at least 1) |
| `max` | Most the protagonist can carry, `0` = no limit |
| `places` | Further scenes, containers or NPCs (`at`) that hold some; `hidden` counts in scenes only |

`WEAPON`, `WEARABLE`, `CONTAINER`, `SWITCH`, `CONTAINER_SWITCH`, `CONSTRUCTABLE`, `STATIC` and
`TIME_SKIP` items cannot stack; `store_item_stack` removes the block and its triggers there. A
stack with a `resource` (charges) shares one counter between all pieces; the validator warns.

### Ammunition and fuel

The `resource` of another item can name a stack instead of counting itself, so a bow shoots the arrows
the protagonist carries:

```json
{"resource": {"item_id": "ARROWS", "cost_per_use": 1, "empty_message": "The quiver is empty."}}
```

- There is no `max` or `current`; both are dropped when `item_id` is set. The carried quantity is the
  only count, the carry limit is the stack's `max`. An empty `label` shows the name of the stack item.
- Attack, use and switching on take `cost_per_use` pieces off the carried stack
  (`item_resource_flow.check_and_spend_item_resource`) and run its `on_stack_*` triggers. With too few
  pieces the action is refused and costs nothing. The last use also runs the item's `on_depleted`;
  losing the pieces in another way (dropping them) does not.
- A consumable with such a resource is a tool: it stays when the stack is used up.
- In scripts `resource_current`, `spend`, `refill` and `set_resource` of the item read and change the
  carried stack; `resource_max` is its carry limit (0 = none).
- Renaming the stack item follows the reference. The validator reports one that is missing or has no
  stack (`resource_unknown_stack`), importing a single item without its stack removes the resource.
- In the editor the Resource tab offers "Own counter" or "Stack item".

### In the editor

The item's **Stack** tab holds the quantity at its own start, the carry limit and a read-only list of
all places. How much lies somewhere else is set where it lies: under **Stacks** on the scene page, in
the container's General tab and in the character's Inventory tab (`HeldStacksSection.vue`). They send
the full list of a place as `held_stacks` (`[{item_id, quantity, hidden}]`) to
`PATCH /{template_id}/editor/entity`; `entity_update/held_stacks.py` writes it into the items' `places`,
or into `quantity` for an item that starts there. An update of `stack` without `places` keeps the
stored ones, `"places": []` removes them. Renaming a holder renames its places, deleting it drops them.

## Piles in a session

The engine keeps every item in exactly one holder. A stack therefore consists of **piles**: each is
an own session entity whose `entity_states[<pile>]["cloned_from"]` names the base item and whose
live number is `entity_states[<pile>]["quantity"]`.

- `item_stack_placement.place_item_stacks` creates the piles of `places` at the session start and,
  for regions built later, in `session_expansion`.
- `item_stack_world.StackWorld` / `settle_item_stacks` pours piles of one item together that share a
  holder. The protagonist's pile always has the base ID, so `has_item("COINS")`, `item_to_unlock`
  and guards work unchanged. A pile at 0 goes to `__DESTROYED__`.
- More than `max` stays in the scene with a notice.
- `item_stack_flow.split_carried` splits a part off, which then moves like any item.

Code that moves items needs no stack logic: it moves a pile, and `settle_and_notify` runs afterwards
(turn settlement, commands, script changesets, trigger service, combat).

## Player commands

`/drop`, `/drop_items`, `/give_items`, `/container_put_items`, `/companion_give` and
`/companion_take` accept an amount: `COINS*5` or `5 coins`. Without one the whole stack moves.
Consuming, and using an item in combat, takes one piece.

## Game Master

Both passes see the quantity in the inventory and the scene. Pass 1 names amounts in
`stack_amounts` (`[{item_id, amount}]`). The guardrail `stack_amounts.py` counts: without an amount
one piece is used or handed over and a whole pile is picked up; more than there is becomes a rule
violation. Feature module `item_stacks`.

## Triggers

| Hook | Runs when |
| --- | --- |
| `on_stack_added_script` / `_text` | the protagonist has more than before |
| `on_stack_removed_script` / `_text` | the protagonist has less than before |
| `on_stack_empty_script` / `_text` | the last piece is gone (after `on_stack_removed`) |

In scope: `item_id` (base ID), `quantity`, `old_quantity`, `change` (signed), `amount`. They compare
the carried quantity with the ledger `entity_states["__stacks__"]`, so they fire once per settlement
whatever caused the change. A trigger may change the stack itself (at most five rounds).

## Not included

- Weapons do not use up an ammunition stack when they fire (issue #307, stage 2). A script can do it
  with `tw.objects.remove_quantity("ARROWS")`.
- Weight and item prices.
