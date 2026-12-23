---
slug: settings-and-models
title: Settings, Models & API Keys
category: Settings
order: 10
summary: In-game settings, narration styles, speech, translation, player music, and where API keys live.
contexts: [settings, portal, game]
related: [interface, auto-play, faq]
---

## In-game settings

Open the settings from the header bar or with the gear button in the play view. The dialog
has five tabs; changes apply when you save.

| Tab | What you can change |
| --- | --- |
| **Narrator** | Narration style, narrator turn memory, history compression, NPC chatter, silent protagonist |
| **Text to Speech** | Auto-speak, which channels are read aloud, speech voices for the Game Master and dialogue |
| **Music** | Music and sound-effects volume, your own player music |
| **Translation** | **Bable Fish**: translate all narration and dialogue into your language while it is generated |
| **Display** | Dialog skin (Auto or a specific look), text density and size, scene sidebar on/off |

Every tab and control has a short hint; the play view keeps the adventure's skin, so the
story looks the way the adventure intends while the journal (chat bubbles, character stage,
action bar) follows your chosen skin.

## Display and reading comfort

- **Dialog skin** changes colors, fonts and shapes of the journal without moving anything
  around. **Auto** picks the skin that fits the adventure's tone or author choice.
- **Text density** and **text size** adjust spacing and font size for the story feed and
  panels. Your browser remembers display preferences.
- The **scene sidebar** shows passages, discoveries and switches next to the story on wide
  screens; on narrow screens they are tabs above the feed.

## Speech and music

- **Auto-speak** reads new story passages aloud with the voices configured for the adventure
  and characters. It only speaks passages that arrive after you switch it on.
- **Two speech voices:** the Game Master reads the narration, readables and system notes, and
  spoken lines of the protagonist and NPCs use the *Dialogue* voice. The **Text to Speech** tab
  lists both under **Speech voices**; a provider, voice and model chosen there applies to this
  session. The administrator sets the defaults in **Administration → Speech** and owns the API
  keys; **Admin default** next to a slot returns it to the administrator's setup.
- Browsers block audio until you have interacted with the page once; a click on the page
  unlocks sound. Speech pauses automatically during combat.
- Speech output needs a text-to-speech provider configured on the server; if it is off, the
  Text to Speech tab explains that an administrator has to enable it.
- The **Music** tab holds the music and sound-effects volume and your own player music.
- **My music** (portal) lets you collect tracks from URLs or uploads, group them into
  playlists and choose a profile for exploring and combat music.

## Models and API keys

Model selection is server-wide: an administrator picks which model runs each pass in
**Administration → Intelligence** (Mechanics, Narration, World-Builder, Memory) and
**Play-Agent**. Players do not choose models during play.

Some providers can be paid with **your own API key** (Bring Your Own Key). The admin sets a
policy per provider:

- *server key* — the server pays; you don't need a key.
- *optional personal key* — you may store your own key; otherwise the server key is used.
- *required personal key* — the provider only works with your own key.
- *disabled* — the provider is unavailable.

If a provider requires your key, the portal banner and the **Profile** page tell you which
key is missing. Add it under **Profile → API keys**; keys are encrypted on the server and
only used for your own requests. A rejected key is reported as an authentication error and
never silently replaced by the server key.

## Troubleshooting a turn

If a turn fails or no narration appears, check the portal banner first: it reports a missing
API key or an unconfigured model. Rate limits, timeouts or provider errors show up as a
system message in the chat; after fixing the cause, resend your action or retry the turn.
