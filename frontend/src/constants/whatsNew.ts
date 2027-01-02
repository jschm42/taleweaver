/**
 * Notes of the "What's new" dialog, newest first. Add an entry when a release changes how
 * existing adventures or settings behave. `id` must stay stable: it marks what a user has seen.
 */
export interface WhatsNewEntry {
  id: string
  version: string
  title: string
  summary: string
  points: { label: string; text: string }[]
  /** What the reader should check or do. */
  action?: string
}

export const WHATS_NEW: WhatsNewEntry[] = [
  {
    id: 'item-stacks-2027-01',
    version: '0.9.0-beta',
    title: 'Coins, arrows and potions that stack',
    summary: 'This affects you if you write adventures. Existing adventures play as before.',
    points: [
      {
        label: 'One item, many pieces',
        text: 'Switch on the quantity in the Stack tab of an item. Under Stacks on a scene, a container or a character you say how much lies there; whatever the player picks up adds to one stack.',
      },
      {
        label: 'Tabs for Stack, Resource and Switch',
        text: 'The item editor shows them as tabs of their own instead of the Advanced properties panel. Action guards are now in the Triggers tab.',
      },
      {
        label: 'Bows that shoot your arrows',
        text: 'The Resource tab of an item can name a stack item instead of counting itself. Every shot then takes an arrow from the stack the player carries.',
      },
      {
        label: 'Scripts can count',
        text: 'tw.player.quantity("COINS") asks for the quantity, remove_quantity and move_quantity pay with it. New triggers run when the stack grows, shrinks or is used up.',
      },
    ],
  },
  {
    id: 'rest-items-2027-01',
    version: '0.9.0-beta',
    title: 'Beds, campfires and broken clocks',
    summary: 'This affects you if you write adventures. Existing adventures play as before.',
    points: [
      {
        label: 'A new item type',
        text: 'Items of the type Rest / time skip offer ready-made times such as Sleep until morning, a free choice within a range, or both. Negative times turn the clock back.',
      },
      {
        label: 'A Resting page in the editor',
        text: 'Switch resting or the /rest command off, set its range, and choose what a rest restores and which status effects it sets or cures.',
      },
      {
        label: 'A script after every rest',
        text: 'The new trigger On Rest runs after each rest and knows how long it was and whether something interrupted it.',
      },
    ],
  },
  {
    id: 'buzz-hints-2026-12',
    version: '0.9.0-beta',
    title: 'Buzz has a hint for you',
    summary: 'This affects every adventure. An old fairy replaces the Hints page with the walkthrough.',
    points: [
      {
        label: 'Call him when you are stuck',
        text: 'Press the Hint card, the H key or type /hint. Buzz flies in and asks whether you want a brief hint for 100 XP or a detailed one for 250 XP.',
      },
      {
        label: 'Made for your situation',
        text: 'The Game Master writes the hint for the chapter you are in and for what you have already done. Buzz reads it aloud when auto-speak is on.',
      },
      {
        label: 'Auto-Play',
        text: 'The Play-Agent may use a chapter’s walkthrough once you bought a detailed hint there. Chapters you unlocked earlier stay unlocked.',
      },
    ],
  },
  {
    id: 'editor-assistant-2026-12',
    version: '0.9.0-beta',
    title: 'An assistant in the editor',
    summary: 'This affects you if you write adventures. The assistant replaces the World-Builder panel of the editor.',
    points: [
      {
        label: 'Beside every page',
        text: 'Open it with Ctrl+K or the Assistant button. It knows the page you are on, including what you have not saved yet.',
      },
      {
        label: 'Questions and changes',
        text: 'Ask, for example, which quests use an item or why a door never opens. When you describe a change, you get a card with every field before and after. Leave out what you do not want, apply the rest, and undo it with one click.',
      },
      {
        label: 'New places and quests',
        text: 'Ask for “an apartment for this character” and you get the scene, the exit that leads there and the character in it as one proposal. Items, characters and side quests work the same way.',
      },
      {
        label: 'Suggestions for the page',
        text: 'Below the input you find messages that fit the page, such as “Furnish this room”, and fixes for its validation findings.',
      },
      {
        label: 'Small by default',
        text: 'The assistant reads the page and what belongs to it. Switch on the whole adventure for questions about everything; the estimated tokens stand next to the switch.',
      },
      {
        label: 'One conversation per adventure',
        text: 'It stays while you switch pages and is stored in this browser only.',
      },
    ],
  },
  {
    id: 'dice-checks-2026-12',
    version: '0.9.0-beta',
    title: 'The dice now decide',
    summary: 'This affects adventures with the rule mode RPG. Until now a failed check only changed the narration.',
    points: [
      {
        label: 'A failed check has consequences',
        text: 'What depended on it does not happen: no item, no open door, no solved quest. The same attempt fails again until something has changed, such as a new item.',
      },
      {
        label: 'Narrow success',
        text: 'If you miss the number by 3 or less, it still works, but at a price, often 10 stamina.',
      },
      {
        label: 'Risky answers show your chance',
        text: 'Authors can put a check on an answer in a conversation. You see the attribute and your chance before you choose, and then the die rolls.',
      },
    ],
    action: 'If you do not want the Game Master to ask for checks in an adventure, switch the feature module Dice checks off in the editor.',
  },
  {
    id: 'elevenlabs-voices-2026-12',
    version: '0.9.0-beta',
    title: 'New voices for ElevenLabs',
    summary: 'ElevenLabs removes its old default voices after December 31, 2026. This affects you if TaleWeaver reads aloud with ElevenLabs.',
    points: [
      {
        label: 'Replaced automatically',
        text: 'Characters and narrators with one of these voices now speak with a successor. You do not need to change your adventures, but some characters sound different.',
      },
      {
        label: 'Characters without a chosen voice',
        text: 'TaleWeaver picks a voice for them. That pick may change once with this update; afterwards it no longer shifts when other characters join the adventure.',
      },
      {
        label: 'Paid ElevenLabs plan needed',
        text: 'The new voices come from the ElevenLabs Voice Library, which works through the API only with a paid plan.',
      },
    ],
    action: 'Listen to your characters once. If a voice does not fit, choose another one on the page of the character in the editor.',
  },
  {
    id: 'dynamic-chapters-2026-12',
    version: '0.9.0-beta',
    title: 'Dynamic chapters start differently',
    summary: 'This affects adventures whose chapters use the progression mode Dynamic. Linear adventures start as before.',
    points: [
      {
        label: 'No automatic first chapter',
        text: 'A new game starts without an active chapter, unless the start scene is the activation scene of a chapter or a script starts one.',
      },
      {
        label: 'Activation scenes switch chapters',
        text: 'Entering the activation scene of another chapter now replaces the active one. The chapter left behind is not completed and starts again, with its start script, when its scene is entered again.',
      },
      {
        label: 'tw.sequences.clear() is permanent',
        text: 'The chapter stays cleared until a script or an activation scene starts one. This also works in Linear mode.',
      },
    ],
    action: 'If your dynamic adventure relied on the first chapter starting by itself, set its activation scene to the start scene. The validation in the editor lists chapters that never start.',
  },
]
