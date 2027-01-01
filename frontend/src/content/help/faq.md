---
slug: faq
title: FAQ & Troubleshooting
category: Reference
order: 10
summary: Quick answers to common questions about sessions, audio, keys, rejected actions and the guide itself.
contexts: [portal, game]
related: [settings-and-models, playing, interface, auto-play]
---

## Sessions and progress

**Can I leave in the middle of an adventure?**
Yes. Use `/exit` or the exit button in the header (on phones and tablets: **More** `…`, then **Leave Game**). The session is saved; resume it from
**Sessions** or the **Continue** row in the library.

**Can I undo a turn?**
Checkpoints are created automatically at milestones. Open **Log** (`J`) to see them and
return to an earlier one. Restoring a checkpoint shows a confirmation first.

**Can I play the same adventure with another hero?**
Start a new session and pick another hero from the adventure's roster, or import one from
**My characters**. In your own adventures you can also turn a character you wrote into a hero:
in the adventure editor, open its menu on the **Characters** page and choose **Copy to My
characters**.

**How long do I stay signed in?**
Tick **Remember Me** on the sign-in page to stay signed in on that device for 30 days, also after
closing the browser. Without it the sign-in ends when you close the tab, and after 24 hours at the
latest. Changing your password signs out all other devices.

## The game master

**Why did my action not work even though the narration sounded good?**
The engine checks actions before narration. Locked doors, missing items and impossible
actions fail deterministically; the narrator describes the failure. Find the key, code or
tool the world expects.

**Why does a character not know who I am?**
Characters only know what they have seen, heard or were told. First impressions and gossip
matter; `/listen` can reveal what people say to each other.

**What does a hint cost?**
Buzz asks 100 XP for a brief hint and 250 XP for a detailed one (**Hint** card, `H` or `/hint`).
Hearing the last hint again is free. The Play-Agent can use a chapter's walkthrough only after you
bought a detailed hint there, and never spends your XP itself.

## Auto-Play, voices and keys

**How do I stop Auto-Play?**
Press **Stop** in the agent panel or type `/playagent off`. You get control back
immediately. See [Auto-Play](help:auto-play) for instructions and styles.

**Why is there no sound?**
Click the page once to unlock browser audio, check that auto-speak is on in settings, and
make sure the administrator has configured a text-to-speech provider. Auto-speak only reads
passages that arrive after you enable it.

**The chat says a personal API key is required.**
The admin set that provider to "player pays". Add your key under **Profile → API keys**.
More in [Settings & Models](help:settings-and-models).

**The same error repeats.**
A provider error, rate limit or timeout is shown as a system message. Wait briefly, then
resend your action. If it persists, check the portal banner or ask your administrator.

## This guide

**How do I get back here?**
Open the journal and pick **Guide** (`G`), type `/help`, or use **Player Guide** in the
portal sidebar. `/help <topic>` opens a topic directly, for example `/help combat`.

**Is the guide available offline?**
Yes. It ships with the app and needs no network connection; it always matches your installed
version.
