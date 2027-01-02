<div align="center">

<img src="frontend/src/assets/svg/app-logo.svg" alt="TaleWeaver Logo" width="100" height="100" />

# TaleWeaver

**An AI tells the story. Real game rules keep it honest.**

Play and build illustrated, voiced text adventures on your own machine. Free and open source.

**No subscription.** Bring your own API key or run a local model.

[![License: MIT](https://img.shields.io/badge/license-MIT-0ea5e9.svg)](LICENSE)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776ab?logo=python&logoColor=white)
![Vue 3](https://img.shields.io/badge/Vue%203-SPA-42b883?logo=vue.js&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ed?logo=docker&logoColor=white)

[Try it](#-try-it-in-5-minutes) · [Features](#-features) · [TaleClash](#-taleclash-card--dice-duels) · [Create](#-create-your-own-adventures) · [Docs](#-documentation) · [Contributing](#-contributing)

<a href="https://youtu.be/S7-gSF_bVRM"><img src="docs/screenshots/trailer.jpg" alt="Watch the TaleWeaver trailer on YouTube: a diner waitress guards a locked door, titled This A.I. says no" width="820" /></a>

<sub>▶ <a href="https://youtu.be/S7-gSF_bVRM">Watch the trailer on YouTube</a> (AI-generated voices, images and music)</sub>

</div>

## 🎯 What makes it different

In many AI text games you can talk your way through any locked door, and the key in your pocket may be gone a page later. The story is all there is, so the story can forget.

TaleWeaver keeps the world in a game engine. You type whatever you like, the engine checks locks, inventory, dice and scripts, and only then does the AI describe what happened. No key, no door, however charming you are.

## ⚡ Try it in 5 minutes

**Linux / macOS**

```bash
git clone https://github.com/jschm42/taleweaver.git && cd taleweaver
chmod +x setup.sh && ./setup.sh && ./run.sh
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/jschm42/taleweaver.git; cd taleweaver
.\setup.ps1
.\run.ps1
```

You need Git and Node.js. The setup script installs Python 3.13 and Poetry itself if they are missing.

**Docker:** `bash scripts/docker-setup.sh` ([details](docs/docker.md))

Open `http://localhost:5173` (Docker: `https://localhost:5173`, where the browser warns about the self-signed certificate), create the administrator account, follow the setup assistant and start an adventure from the catalog. The easiest way is **Connect with OpenRouter**: sign in there and pick one of three suggested model sets, no key to copy. Keys of other providers go under **Administration → API keys**. TaleWeaver itself costs nothing: with a cloud API key you pay the provider only for what you use, with a local **Ollama** or another OpenAI-compatible server you pay nobody; the [model guide](docs/model-selection.md) helps you choose. Your games and keys stay on your machine, and only the AI services you configure receive the text they need.

## 👀 See it in action

<table>
  <tr>
    <td width="33%"><a href="docs/screenshots/clips/talk.webp"><img src="docs/screenshots/clips/talk.webp" alt="Clip: the player asks a waitress a question and she answers" /></a></td>
    <td width="33%"><a href="docs/screenshots/clips/combat.webp"><img src="docs/screenshots/clips/combat.webp" alt="Clip: turn-based combat with attack cards and a dice roll" /></a></td>
    <td width="33%"><a href="docs/screenshots/clips/build.webp"><img src="docs/screenshots/clips/build.webp" alt="Clip: a story idea is typed into the World-Builder, then the editor shows a map and scenes" /></a></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Talk</b> to anyone in your own words</sub></td>
    <td align="center"><sub><b>Fight</b> with cards and dice</sub></td>
    <td align="center"><sub><b>Build</b> your own world from an idea</sub></td>
  </tr>
</table>

Click a clip to enlarge it. More pictures are in the [screenshot gallery](docs/gallery.md).

## 📱 Play on your phone

<table>
  <tr>
    <td width="240"><a href="https://youtube.com/shorts/1GyRWkDjYOU"><img src="docs/screenshots/mobile-trailer.jpg" alt="Watch the mobile trailer on YouTube: a hand holds a phone with a card fight, titled A quiet story. On your phone." width="220" /></a></td>
    <td valign="middle">
      <p>TaleWeaver runs on your computer, and you play in your phone's browser: story, map, inventory and fights all fit the small screen.</p>
      <p>With the <a href="docs/docker.md">Docker setup</a>, open <code>https://&lt;your computer's address&gt;:5173</code> on a phone in the same network. The browser warns about the self-signed certificate; the guide shows how to <a href="docs/docker.md#installing-taleweaver-as-an-app">set up a trusted one and install TaleWeaver as an app</a>.</p>
      <p>▶ <a href="https://youtube.com/shorts/1GyRWkDjYOU">Watch "A quiet detective story. On your phone." on YouTube</a><br /><sub>AI-generated voices, images and music. The adventure shown is still in development.</sub></p>
    </td>
  </tr>
</table>

## ✨ Features

<table>
<tr>
<td width="50%" valign="top">

### For players

- **Free input:** say or do anything; characters answer in speech bubbles and with their own voices.
- **Real consequences:** quests, locks, crafting, skill checks and turn-based combat.
- **Living characters:** they remember you, gossip, follow daily routines and can join your party.
- **Your hero, your music:** reusable characters and your own playlists for exploring and combat.
- **Ways back:** automatic checkpoints, manual saves, a journal and a built-in player guide.
- **[Auto-Play](docs/play-agent.md):** let an AI play your hero while you watch.

</td>
<td width="50%" valign="top">

### For authors

- **World-Builder:** turn a story idea or a [detailed blueprint](docs/world-builder-syntax.md) into a playable adventure.
- **Visual editor:** scenes, exits, characters, items, quests, regions and cut-scenes.
- **[Python scripting](docs/scripting_engine.md):** sandboxed event scripts for puzzles and twists.
- **Validation:** finds unreachable rooms and plot holes, and suggests repairs.
- **Voices, images and music:** cloud services or local models.
- **Portable packages:** share adventures as `.adz` files or [host your own library](docs/custom-adventure-library.md).

</td>
</tr>
</table>

## 🃏 TaleClash: Card & Dice Duels

A fast card-and-dice duel built into TaleWeaver (experimental). Place fighters on three paths, spend Ember and dice, and bring your opponent's Vitality down to 0. It comes with 200 illustrated cards and 5 starter decks, and you can design and share your own ([rules](frontend/src/content/taleclash_rules.md)).

<table>
  <tr>
    <td width="50%"><a href="https://youtu.be/Q656uAwOaLs"><img src="docs/screenshots/taleclash-trailer.jpg" alt="Watch the TaleClash trailer on YouTube: Waitress Betty beside three cards, titled She brought a deck" /></a></td>
    <td width="50%"><a href="docs/screenshots/taleclash-duel.jpg"><img src="docs/screenshots/small/taleclash-duel.jpg" alt="TaleClash duel board with fighters on three paths" /></a></td>
  </tr>
  <tr>
    <td align="center"><sub>▶ <a href="https://youtu.be/Q656uAwOaLs">Watch the TaleClash trailer on YouTube</a> (AI-generated voices, images and music)</sub></td>
    <td align="center"><sub>The duel board</sub></td>
  </tr>
</table>

## 🛠️ Create your own adventures

Describe an idea and let the World-Builder write the first version, then change whatever you like in the visual editor. Prefer to work with a coding agent such as Claude Code or Cursor? Agent skills teach it the TaleWeaver formats, and the built-in MCP server lets it build, validate and illustrate adventures in your running TaleWeaver:

```bash
npx github:jschm42/taleweaver --all /path/to/project --format claude
```

See [Create adventures with AI agents](docs/ai-agents.md). Finished adventures are welcome in the [community repository](https://github.com/jschm42/taleweaver-adventures), which feeds the in-app catalog.

## 📚 Documentation

| Topic | Guides |
| --- | --- |
| Set up | [Docker](docs/docker.md) · [Models and providers](docs/model-selection.md) · [Token costs](docs/token-cost-guide.md) · [User registration](docs/user-registration.md) |
| Local AI | [Text models](docs/custom-openai-compatible.md) · [Images](docs/local_stable_diffusion.md) · [Speech](docs/openai-compatible-tts.md) |
| Create | [Blueprint manual](docs/world-builder-blueprint-manual.md) · [Scripting](docs/scripting_engine.md) · [AI agents](docs/ai-agents.md) · [MCP server](docs/mcp-server.md) |
| Develop | [Development setup](docs/development.md) · [Testing](docs/testing.md) · [Third-party licenses](docs/licenses.md) · [Specifications](docs/specs) |

How to play is explained in the app itself: sidebar → **Player Guide**.

## 🤝 Contributing

Bug reports, ideas, documentation fixes, code and adventures are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains the setup, the checks and the pull request process.

- **Questions and ideas:** [Discussions](https://github.com/jschm42/taleweaver/discussions)
- **Bugs:** [Issues](https://github.com/jschm42/taleweaver/issues) (please remove API keys and personal data from logs)
- **Planned features:** [Roadmap](ROADMAP.md)
- **Adventures:** [taleweaver-adventures](https://github.com/jschm42/taleweaver-adventures)

## 📜 License & AI transparency

- **Repository License:** All original source code, documentation, and human-authored assets in this repository are licensed under the MIT License, except for adventure content. See the [`LICENSE`](LICENSE) file for the full legal text.
- **Adventure Content:** Adventures and their content are licensed under [CC-BY-NC 4.0](LICENSE-CC-BY-NC-4.0).
- **Third-Party Software:** Packaged versions contain the license texts of all included packages and fonts, see [Third-party licenses](docs/licenses.md).
- **AI Transparency:** Players are told before their first game that the Game Master is an AI. The sign-in page says that its background images are AI-generated, and the portal footer explains which content AI creates.
- **AI-Generated Assets:** Some image assets included in this repository were generated using third-party AI models, including Black Forest Labs' FLUX 2/3, OpenAI's GPT Image 2.5 Sunburst (`openai/gpt-image-2.5-sunburst`), and Google's Nano Banana 3 (accessed via API / OpenRouter). Under the respective providers' API terms, these outputs are generally permitted for open-source and commercial use, though purely AI-generated imagery may not be eligible for copyright protection in many jurisdictions. These assets remain subject to each provider's acceptable use policies and terms of service. Embedded provenance metadata or watermarks (such as SynthID or C2PA credentials) should not be intentionally stripped or altered to obscure their origin.
