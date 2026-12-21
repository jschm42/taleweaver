# AI Transparency

Players must know that they play with an AI. The EU AI Act (Regulation (EU) 2024/1689, Art. 50)
asks for this information at the latest at the first interaction. This page lists where
TaleWeaver gives it. It is not legal advice; whoever runs a public server checks their own duties.

| Where | What the player sees |
| --- | --- |
| Before the first game | A notice that the Game Master is an AI and that story, images, voices and music may be AI-generated. The game (narration, speech) only opens after **Got it, start playing**. It covers new games, continued games and direct links. |
| In the game | Narration is labelled **AI Game Master**. |
| Portal footer | One line on AI content with a link to the About dialog. |
| About dialog | The full list of AI-generated content. |

The confirmation is stored in the browser per user (`frontend/src/store/aiNotice.ts`), so the
notice appears again in another browser. When its content changes substantially, raise the version
in `STORAGE_PREFIX` and every player sees it once more.
