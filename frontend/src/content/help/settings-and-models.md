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

Open the settings from the header bar in the play view, on phones and tablets with the
**More** button (`…`) in the action bar. The dialog
has five tabs; changes apply when you save.

| Tab | What you can change |
| --- | --- |
| **Narrator** | Narration style, narrator turn memory, history compression, NPC chatter, silent protagonist |
| **Text to Speech** | Auto-speak and which channels are read aloud |
| **Music** | Music and sound-effects volume, your own player music |
| **Translation** | **Bable Fish** (story language while generated), **Reading Help** (tap words to look them up or translate bubbles), and **My Language** |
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
- Speech voices, models and providers are server-wide: an administrator configures them in
  **Administration → Speech** (the Game Master narration and the spoken dialogue lines can use
  different setups). Players choose which passages are read aloud in the **Text to Speech** tab.
  With ElevenLabs, the same page has voice parameters such as stability and similarity. They apply
  to all voices.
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

**Admins:** the quickest start is **Connect with OpenRouter** in the setup assistant or under
**Administration → API keys**. Sign in there, then choose one of three suggested model sets for
text and images. No key to copy; you pay OpenRouter for what you use.

## Troubleshooting a turn

If a turn fails or no narration appears, check the portal banner first: it reports a missing
API key or an unconfigured model. Rate limits, timeouts or provider errors show up as a
system message in the chat; after fixing the cause, resend your action or retry the turn.
A retry goes on where the turn stopped: results that already counted, such as lost health or
used items, are not applied a second time.
