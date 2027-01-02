# Assets & Attribution

This document provides transparency regarding the creation, licensing, and origins of all visual, audio, and design assets bundled with TaleWeaver.

---

## 🎨 Visual Assets & Artwork

- **AI-Generated Imagery:**
  > "Visual assets generated via Black Forest Labs FLUX / OpenAI API. Distributed under MIT License / Public Domain equivalent."
  - Models utilized include **FLUX.1 [schnell]**, **FLUX.2 [klein]** (Black Forest Labs), and OpenAI image APIs.
  - Exception: the artwork of the TaleClash base cards is under CC BY 4.0, like the cards themselves (see the license on each card).

- **README Clips (`docs/screenshots/clips/`):**
  - Screen recordings of the running app, shortened, without sound. They show AI-generated artwork from the adventures *Sledge and Order* and *Test-Lab* (CC BY-NC 4.0).

- **Setup Assistant Pictures (`frontend/src/assets/setup/`):**
  - AI-generated cover pictures of the adventures *Alderford*, *Echo Archive*, *The Alchemist's Folly*, *Quantum Quest*, *Sledge and Order* and *Proxima 9* by Jean Schmitz, reduced in size. He releases these six files under the MIT License; the adventures themselves and their full-size pictures stay under CC BY-NC 4.0. To replace them, exchange the files and the names in `frontend/src/components/setup-wizard/WizardStage.vue`.

- **Trailer Pictures (`docs/screenshots/trailer.jpg`, `docs/screenshots/taleclash-trailer.jpg`, `docs/screenshots/mobile-trailer.jpg`):**
  - Thumbnails of the [TaleWeaver trailer](https://youtu.be/S7-gSF_bVRM), the [TaleClash trailer](https://youtu.be/Q656uAwOaLs) and the [mobile trailer](https://youtube.com/shorts/1GyRWkDjYOU) with a play button added. They contain AI-generated artwork.

- **Vector Graphics & SVGs:**
  - UI vector assets and stylistic illustrations created with assistance from [Recraft.ai](https://www.recraft.ai).

- **User & NPC Avatars:**
  - Procedural avatar sets generated via [DiceBear](https://www.dicebear.com/).

---

## 🗡️ Icons & UI Elements

- **RPG-Awesome:** Game mechanic icons and inventory symbols from [RPG-Awesome](https://nagoshiashumari.github.io/Rpg-Awesome/) (font: SIL OFL 1.1, CSS: MIT; the project's license file is a BSD 2-Clause text, kept in `frontend/public/assets/fonts/licenses/`).
- **Lucide Icons:** System and interface iconography from [Lucide](https://lucide.dev/) (ISC License).

---

## 🔤 Typography & Fonts

- **Press Start 2P:** [CodeMan38](http://www.zone38.net/font/) via Google Fonts (SIL Open Font License 1.1).
- **Acme:** [Huertatipografica](http://www.huertatipografica.com.ar) via Google Fonts (SIL Open Font License 1.1).
- **Orbitron:** [Matt McInerney](http://thesimplist.com) via Google Fonts (SIL Open Font License 1.1).
- **IM Fell English / IM Fell English SC:** [Igino Marini](http://iginomarini.com) via Fontsource (SIL Open Font License 1.1) — Chronicle and Grimoire dialog skins.
- **Courier Prime:** [Alan Dague-Greene](http://quoteunquoteapps.com/courierprime) via Fontsource (SIL Open Font License 1.1) — Noir dialog skin.
- **Special Elite:** [Astigmatic](http://www.astigmatic.com) via Fontsource (Apache License 2.0) — Noir dialog skin.
- **Share Tech Mono:** [Carrois Apostrophe](http://www.carrois.com) via Fontsource (SIL Open Font License 1.1) — Terminal dialog skin.
- **Creepster:** [Sideshow](https://fonts.google.com/specimen/Creepster) via Fontsource (SIL Open Font License 1.1) — Eldritch dialog skin.
- **Bangers / Comic Neue:** [Vernon Adams](https://fonts.google.com/specimen/Bangers) and [Craig Rozynski](http://comicneue.com) via Fontsource (SIL Open Font License 1.1) — Toon dialog skin.

---

## 🎵 Audio & Music

- **Ambient Music:** Background tracks in `frontend/public/assets/audio/` were generated with [Suno](https://suno.com) under a paid subscription, which grants commercial use rights per Suno's Terms of Service. Distributed with TaleWeaver under the MIT License; feel free to reuse them.
- **Combat Sound Effects:** Sound effects in `frontend/public/assets/audio/combat/` were generated with [Stable Audio](https://stability.ai) (Stable Audio 3 Medium, Stability AI Community License) via local ComfyUI inference, with prompt conditioning aided by Qwen, and post-processed with FFmpeg (silence trimming & EBU R128 loudness normalization). Distributed with TaleWeaver under the MIT License / Public Domain equivalent.

---

## 📜 Licensing Summary

- The TaleWeaver codebase is licensed under the [MIT License](LICENSE).
- Third-party packages keep their own licenses; packaged versions contain all license texts ([details](docs/licenses.md)).
- The repository contains no adventures. Those in the [online library](https://github.com/jschm42/taleweaver-adventures), including the default adventure *The Architect*, are licensed under [CC BY-NC 4.0](LICENSE-CC-BY-NC-4.0).
- Visual assets generated via Black Forest Labs FLUX / OpenAI API are distributed under MIT License / Public Domain equivalent.
- Ambient music generated with Suno (paid subscription) is distributed under the MIT License.
- Combat sound effects generated with Stable Audio 3 Medium are distributed under the MIT License / Public Domain equivalent.
