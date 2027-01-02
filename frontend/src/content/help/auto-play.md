---
slug: auto-play
title: Auto-Play (Play-Agent)
category: AI Companion
order: 10
summary: Let an AI play as your hero, give it instructions, and choose how it talks and plays.
contexts: [auto-play]
related: [interface, playing, settings-and-models]
---

## What Auto-Play does

The **Play-Agent** plays the adventure in the role of your hero. Use it to watch the story
unfold, to get past a part you are stuck on, or to let the adventure play itself while you
listen. It sees only what you see: hidden objects, secret exits, lock codes and GM notes stay
hidden, and unexplored places remain unnamed on its map.

## Starting and stopping

- Pick the **Auto-Play** card in the action bar, or type `/playagent` (or `/playagent on`).
- The control panel floats at the top right of the stage (on a phone it is a tab, see below). **Stop** (the square button) or
  `/playagent off` gives control back to you at any time.
- The agent stops on its own when the adventure is won or lost, and after three stuck turns
  in a row.
- While the agent plays, the chat input talks to the agent. Plain text or `/instruct <text>`
  becomes its instruction — for example "Ask the innkeeper about the missing girl". The
  instruction has priority over its own plans until it reports done or impossible; clear it
  with `/instruct clear` or the **x** button. `/help` still opens this guide.
- Other commands wait until you are back in control, so you and the agent never act at once.

## The control panel

| Control | Effect |
| --- | --- |
| **Auto / Step** | Auto plays turn after turn; Step plays one turn per **Next Step** press |
| **Pause / Resume** | Holds Auto mode after the current turn |
| **Delay between steps** | Extra pause before the next turn in Auto mode |
| **Wait for speech** | Waits until text-to-speech finishes reading (needs auto-speech) |
| **Play style** | Casual, Bureaucrat, Powerplayer or a custom description |
| **Dialogue** | Taciturn, Normal, Talkative or Full roleplay |
| **Use walkthrough** | Follow the walkthrough of a chapter in which you bought a detailed hint |
| **Thoughts** | The hero's inner voice: what the agent noticed, plans and did |

**Minimize** shrinks the panel to a small dock at the bottom right that keeps the latest
thought and the main controls. Your browser remembers whether it was minimized.

### On a phone

The agent never covers the story there: it runs in its own tab with a **robot** icon at the right
end of the tabs above the story. The light shows whether it plays, thinks or is paused. Tap the
tab to open the control panel in place of the story; tap it again (or **Minimize**) to read on
while the agent keeps playing. The button next to it is **Pause / Resume**, or **Next Step** in
Step mode.

## Commands

| Command | Effect |
| --- | --- |
| `/playagent` / `/playagent on` / `/playagent off` | Start or stop the agent |
| `/playagent casual\|bureaucrat\|powerplayer` | Start with a play style |
| `/playagent personality custom <text>` | Custom play style |
| `/playagent dialogue taciturn\|normal\|talkative\|roleplay` | How much it talks |
| `/instruct <text>` or `/playagent do <text>` | Tell it what to do next |
| `/instruct clear` | Remove the instruction |
| `/playagent step on\|off` | Step or Auto mode |
| `/playagent walkthrough on\|off` | Allow use of unlocked walkthroughs |
| `/playagent delay <seconds>` | Delay between turns (0–300) |
| `/playagent tts on\|off` | Wait for text-to-speech before the next turn |

## What the agent can do

It moves through exits, unlocks doors with keys and discovered codes, uses `/travel` on the
known map and `/fast_travel` between unlocked travel points. It inspects, searches, reads,
takes, drops, uses, combines, crafts and consumes items, opens containers, gives items to
characters, flips switches, uses talents, steers companions, answers choice dialogs and
fights with a tactical combat brain. It knows your current chapter and quests and works
towards them.

Admins can set the play style defaults and the agent's model under **Play-Agent** in the
admin page.
