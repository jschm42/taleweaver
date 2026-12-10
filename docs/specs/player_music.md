# Player Music: Own Playlists per Game Situation

Players keep their own music and TaleWeaver plays it during adventures, switching playlists with the
game situation (exploring, fighting). The idea came from
[discussion #133](https://github.com/jschm42/taleweaver/discussions/133).

Streaming services without a direct audio stream (YouTube, Spotify) are out of scope, and so is
fetching audio on the server (yt-dlp): the browser plays every track itself through the native
`<audio>` element, which is what cross-fading and ducking need.

## 1. Status

| Phase | Content | Status |
| --- | --- | --- |
| 1 | Direct audio URLs, profiles with *Exploring* and *Combat*, the three playback modes, the "My music" page | implemented |
| 2 | Situations *Cut-scene*, *Victory*, *Game over*; a profile per session; resuming the exploring track after a fight; a track-title hint; an adventure combat track for authors (`combat_track_id`) | planned |
| 3 | Local files and folders chosen in the browser (File System Access API, handles in IndexedDB) | planned |
| 4 | Scene moods (`WorldScene.mood` from a small fixed catalog, editor, World-Builder, manifest, `tw.audio.set_mood`) and matching profile situations | planned |

Uploading music files to the server is deliberately left out for now (legal risk on public
instances, storage). If it comes later, files must live outside the public `/data` mount or behind
a blocked prefix and be streamed through signed, short-lived URLs, because the `<audio>` element
cannot send the Bearer token.

## 2. Data model

| Table / key | Content |
| --- | --- |
| `user_music_tracks` | `id`, `user_id`, `kind` (`url`), `title`, `artist`, `url` |
| `user_music_profiles` | `id`, `user_id`, `name`, `situations` (`{situation: [track id, ...]}`), `shuffle` |
| `User.game_settings["player_music"]` | `{"mode": "fill", "profile_id": "<id>" or null}`; player-owned (`USER_SCOPED_GAME_SETTING_KEYS`) |

Limits: 500 tracks and 20 profiles per player, 200 tracks per situation. Unknown situations and
track ids are dropped when a profile is saved or read (`engine/music/catalog.normalize_situations`).

URLs must be `https://` (`http://` only for `localhost` / `127.0.0.1`), at most 2000 characters,
without spaces or control characters. The server stores them but never requests them, so there is
no server-side fetch (no SSRF). Track URLs of self-hosted servers often carry credentials in the
query string (Subsonic `u`, `t`, `s`, Jellyfin `api_key`); the "My music" page shows them masked,
and `engine/music/catalog.mask_track_url` masks them for logs.

The Content-Security-Policy allows `media-src 'self' data: blob: https: http://localhost:*
http://127.0.0.1:*` (in `frontend/index.html` and in the header set by `backend/main.py`). That
opens media sources only, never scripts.

## 3. API (`/api/music`, `backend/api/routes/user_music.py`)

| Endpoint | Purpose |
| --- | --- |
| `GET /api/music` | tracks, profiles and preferences for the "My music" page |
| `GET /api/music/active` | the game view's playlists: `{mode, profile: {id, name, shuffle, situations: {situation: [track]}} or null}` |
| `POST /api/music/tracks`, `PUT/DELETE /api/music/tracks/{id}` | add, edit, delete a track (deleting removes it from every profile) |
| `POST /api/music/profiles`, `PUT/DELETE /api/music/profiles/{id}` | add, edit, delete a profile (deleting the active one clears the choice) |
| `PUT /api/music/preferences` | `{mode, profile_id}` |

Every endpoint works on the current user's rows only; another user's id answers `404`. Logic
lives in `backend/engine/music/` (`catalog.py`, `library.py`, `preferences.py`).

## 4. Which music plays

The client decides; the turn pipeline is not involved. `composables/usePlayerMusic.ts` lays the
active profile over the session audio (`audio` of `GET /chat`), the same way
`useCutscenePlayer.effectiveAudio` lays a cut-scene track over it. A cut-scene's own track still
wins over everything. The decisions are pure functions in `services/playerMusicQueue.ts`:

| Mode | Exploring | In a fight |
| --- | --- | --- |
| `adventure` | adventure music | adventure music, lowered |
| `fill` (default) | adventure music; own *Exploring* playlist where the scene has no track | own *Combat* playlist; without one as when exploring, lowered |
| `own` | own *Exploring* playlist | own *Combat* playlist; without one the *Exploring* playlist, lowered |

In every mode a track a script starts (`tw.audio.play`, source `script`) and a deliberate
`tw.audio.stop()` win over the player's music. The audio snapshot reports the latter as
`silenced: true`, so the client can tell it from a scene that simply has no track.

"In a fight" means the combat dialog is open (`combatDialogOpen` in `GameView.vue`). The own combat
playlist plays at full volume (`now.duck = false`); everything else is lowered by `audioDuck` as
before.

Playlist playback (`useGameAudio`): a player track does not loop unless its playlist holds only
one track. When it ends, `onTrackEnded` moves the playlist on (`PlaylistCursor`); shuffle plays a
random order per round and never starts a round with the track just played. A track that fails to
load is skipped; after three failures in a row the player's music gives way to the adventure's for
the rest of the visit. Mute, volume and the profile's *Music* switch (`store/musicPolicy.ts`)
apply as for all background music.

## 5. Frontend

* "My music" (`/music`, `views/MusicLibraryView.vue`, `components/music/`), opened from the portal
  sidebar: *Tracks* (add, edit, listen, delete), *Playback* (mode and active profile) and one page
  per profile (name, shuffle, an ordered playlist per situation).
* Types in `types/playerMusic.ts`, requests in `services/playerMusicService.ts`, page state in
  `composables/useMusicLibrary.ts`.

## 6. Tests

`tests/test_player_music.py` (URL rules, masking, API, owner checks), `tests/test_audio_scenes.py`
(`silenced` in the snapshot) and `frontend/tests/playerMusicQueue.test.mjs` (modes, combat
playlist, shuffle, cursor, URL masking).
