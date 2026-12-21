# Player Music: Own Playlists per Game Situation

Players keep their own music and TaleWeaver plays it during adventures, switching playlists with the
game situation (exploring, fighting). The idea came from
[discussion #133](https://github.com/jschm42/taleweaver/discussions/133).

Players collect tracks from two sources: direct audio files and streams, and audio files they
upload. Tracks go into **playlists**; a playlist
plays on its own, or a **profile** picks one playlist per game situation.

Streaming services without a direct audio stream (YouTube, Spotify, Suno) are out of scope: the browser
plays every track itself through the native `<audio>` element, which is what cross-fading and
ducking need.

## 1. Status

| Phase | Content | Status |
| --- | --- | --- |
| 1 | Direct audio URLs, profiles with *Exploring* and *Combat*, the three playback modes, the "My music" page | implemented |
| 1b | Playlists (name, description, link, shuffle), uploaded audio files, featured (promoted) playlists from a JSON file, choosing the active music in the portal profile and in-game | implemented |
| 2 | Situations *Cut-scene*, *Victory*, *Game over*; a choice per session; resuming the exploring track after a fight; a track-title hint; an adventure combat track for authors (`combat_track_id`) | planned |
| 3 | Local files and folders chosen in the browser (File System Access API, handles in IndexedDB) | planned |
| 4 | Scene moods (`WorldScene.mood` from a small fixed catalog, editor, World-Builder, manifest, `tw.audio.set_mood`) and matching profile situations | planned |

## 2. Data model

| Table / key | Content |
| --- | --- |
| `user_music_tracks` | `id`, `user_id` (None for promoted tracks), `kind` (`url` or `upload`), `title`, `artist`, `url` (what the browser plays), `file_name` / `file_size` (uploads), `promoted_key` |
| `user_music_playlists` | `id`, `user_id` (None for promoted playlists), `name`, `description`, `link_url` (e.g. the artist's website), `track_ids` (ordered), `shuffle`, `promoted_key`, `position` |
| `user_music_profiles` | `id`, `user_id`, `name`, `situations` (`{situation: playlist id}`) |
| `User.game_settings["player_music"]` | `{"mode": "fill", "profile_id": "<id>" or null, "playlist_id": "<id>" or null}`; at most one of both ids; player-owned (`USER_SCOPED_GAME_SETTING_KEYS`) |

Limits: 500 tracks, 50 playlists and 20 profiles per player, 200 tracks per playlist, 1000
characters of description. Unknown situations, playlist ids and track ids are dropped when a
profile or playlist is saved or read (`engine/music/catalog.py`). A playlist may hold the
player's own tracks and promoted tracks. Migration `c3e5a7b9d1f2` turned every situation list of
an older profile into a playlist "<profile> - <situation>".

### Stream links

URLs must be `https://` (`http://` only for `localhost` / `127.0.0.1`), at most 2000 characters,
without spaces or control characters. The server stores them but never requests them, so there is
no server-side fetch (no SSRF). Track URLs of self-hosted servers often carry credentials in the
query string (Subsonic `u`, `t`, `s`, Jellyfin `api_key`); the "My music" page shows them masked,
and `engine/music/catalog.mask_track_url` masks them for logs.

### Uploads

`POST /api/music/uploads` (multipart `file`, optional `title`, `artist`) stores an audio file as a
track of kind `upload`. Accepted: mp3, ogg, opus, oga, wav, flac, m4a, aac, webm; the first bytes
must look like audio. Limits per file and per player come from the server settings
`MUSIC_UPLOAD_MAX_FILE_MB` (30) and `MUSIC_UPLOAD_QUOTA_MB` (500); `MUSIC_UPLOADS_ENABLED=false`
switches uploads off (`.env.example`).

Files live in `DATA_DIR/music_uploads/<user id>/<random>.<ext>`. The public `/data` mount refuses
that folder (`SafeStaticFiles._BLOCKED_PREFIXES` in `backend/main.py`). Because the `<audio>`
element cannot send the Bearer token, a track card carries a link
`/api/music/files/<track id>?exp=...&sig=...` signed with `SECRET_KEY` (HMAC-SHA256, valid for 12
to 13 hours, rounded to the hour so the browser can cache the file). Anything else answers 404.
Deleting the track deletes the file.

### Featured (promoted) playlists

`backend/engine/music/promoted_playlists.json` ships playlists every player sees under
*Featured*, can play, choose in a profile or as active music, and copy tracks from, but never
change or delete (their rows have no `user_id`, so every change answers 404). The server imports
the file at start in the background (`engine/music/promoted.py`, `main.lifespan`): it creates or
updates rows by `key` and removes what the file no longer names. Format:

```json
{
  "playlists": [
    {
      "key": "taleweaver-background",
      "name": "TaleWeaver Background Songs",
      "description": "Background songs made for TaleWeaver adventures.",
      "link_url": "https://artist.example.org",
      "shuffle": true,
      "tracks": [
        { "title": "Misty Forest", "artist": "Jean", "url": "https://music.example.org/misty.mp3" },
        { "title": "Stream", "url": "https://music.example.org/a.mp3" }
      ]
    }
  ]
}
```

`key` is `[a-z0-9][a-z0-9_-]*` (at most 64) and keeps the playlist's id stable, so players' choices
survive a restart. A track is identified by its `url` within the playlist, which
must be a direct audio link; a track with any other URL is skipped. `artist` is optional.

### Content-Security-Policy

The Content-Security-Policy allows `media-src 'self' data: blob: https: http://localhost:*
http://127.0.0.1:*` (in `frontend/index.html`, in the header set by `backend/main.py`
and in the `vite preview` header in `frontend/vite.config.ts`; the browser enforces all of them). That
opens media sources only, never scripts.

## 3. API (`/api/music`)

| Endpoint | Purpose |
| --- | --- |
| `GET /api/music` | tracks, playlists (featured first, with their tracks), profiles, preferences and upload limits for the "My music" page |
| `GET /api/music/active` | the game view's music: `{mode, source: {kind: "profile" or "playlist", id, name} or null, situations: {situation: {playlist_id, name, shuffle, tracks}}}`; a single playlist is the `explore` situation |
| `GET /api/music/choices` | preferences plus the names of profiles and playlists (portal profile, in-game settings) |
| `POST /api/music/tracks`, `PUT/DELETE /api/music/tracks/{id}` | add a link (a stream or audio file URL), edit, delete (deleting removes it from every playlist) |
| `POST /api/music/uploads` | upload an audio file as a new track |
| `GET /api/music/files/{id}?exp&sig` | an uploaded file, only with a valid signed link (no Bearer token) |
| `POST /api/music/playlists`, `PUT/DELETE /api/music/playlists/{id}` | add, edit, delete a playlist (deleting removes it from profiles and clears it as active music) |
| `POST /api/music/profiles`, `PUT/DELETE /api/music/profiles/{id}` | add, edit, delete a profile (deleting the active one clears the choice) |
| `PUT /api/music/preferences` | `{mode, profile_id, playlist_id}` |

Every endpoint works on the current user's rows only; another user's id answers `404`, and so does
a change to a featured playlist or track. Routes: `api/routes/user_music.py`,
`user_music_playlists.py`, `user_music_files.py`; logic in `backend/engine/music/`
(`catalog.py`, `library.py`, `playlists.py`, `payloads.py`, `preferences.py`, `uploads.py`, `promoted.py`).

## 4. Which music plays

The client decides; the turn pipeline is not involved. `composables/usePlayerMusic.ts` lays the
active music over the session audio (`audio` of `GET /chat`), the same way
`useCutscenePlayer.effectiveAudio` lays a cut-scene track over it. A cut-scene's own track still
wins over everything. The decisions are pure functions in `services/playerMusicQueue.ts`:

| Mode | Exploring | In a fight |
| --- | --- | --- |
| `adventure` | adventure music | adventure music, lowered |
| `fill` (default) | adventure music; own *Exploring* playlist (or the single active playlist) where the scene has no track | own *Combat* playlist; without one as when exploring, lowered |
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
load is skipped. When every track of a playlist, or three in a row, failed (`shouldGiveUp`), a
toast names the playlist and its situation counts as having none: a fight falls back to the
*Exploring* playlist, exploring to the adventure's music. It is tried again on the next visit or
when the active music is changed. Mute, volume and the profile's *Music* switch (`store/musicPolicy.ts`)
apply as for all background music.

Talewyrd duels do not use the active music: a duel plays the track or playlist of its arena
([Talewyrd, Arenas](talewyrd_card_game.md#arenas)).

## 5. Frontend

* "My music" (`/music`, `views/MusicLibraryView.vue`, `components/music/`), opened from the portal
  sidebar: *Tracks* (add a link, upload files, edit, listen, delete; `MusicTracksPage.vue`,
  `MusicTrackDialog.vue`), *Playback* (mode and the active profile or playlist), *Featured*
  (read-only pages of promoted playlists, `MusicPromotedPage.vue`), *Playlists* (name,
  description, link, shuffle, ordered tracks, "Play in adventures"; `MusicPlaylistPage.vue`) and
  *Profiles* (a playlist per situation; `MusicProfilePage.vue`).
* The portal profile (`components/portal/profile/PlayerMusicChoiceCard.vue`) and the in-game
  settings, tab *Sound* (`components/game/settings/PlayerMusicSetting.vue`) choose the active
  music and the mode with `composables/usePlayerMusicChoice.ts`. The choice is saved at once for
  all adventures and fires `PLAYER_MUSIC_CHANGED_EVENT`, so a running game view reloads
  `/api/music/active`.
* Types in `types/playerMusic.ts`, requests in `services/playerMusicService.ts`, the choice
  encoding in `services/musicChoice.ts`, page state in `composables/useMusicLibrary.ts`.

## 6. Tests

`tests/test_player_music.py` (URL rules, masking, playlists, profiles, preferences, owner
checks), `tests/test_player_music_promoted.py` (featured playlist import, re-import,
read-only), `tests/test_player_music_uploads.py` (file checks, quota, switch,
signed links, the blocked `/data` folder), `tests/test_audio_scenes.py` (`silenced` in the
snapshot) and `frontend/tests/playerMusicQueue.test.mjs` (modes, combat playlist, shuffle,
cursor, URL masking).
