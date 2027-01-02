# Easy Installation: Windows Desktop App and Prebuilt Docker Images

Status: planned for later, nothing built yet. Issues #399 to #403, milestone "Phase E: Easy installation".

TaleWeaver should install, start and update like a normal program, without a terminal, Git, Python, Node.js or Docker. People with a home server or NAS get a ready-made Docker image instead.

## Desktop app

The model is [Hermes Desktop](https://hermesagent.com/docs/getting-started/installation), which solves the same problem: a Python server with a web UI, packaged as an Electron app that brings its runtime along.

| Part | Decision |
| --- | --- |
| Window | Electron: TypeScript like the frontend, and the same Chromium everywhere |
| Content | Python 3.13, packages and built frontend are in the package; the first start builds nothing |
| Server | Started in the background on localhost only, stopped with the window; uvicorn, because gunicorn does not run on Windows |
| Data | Database, adventures, media and keys in the user's data folder, never in the program folder |
| Platform | Windows first; Linux (AppImage) and macOS (DMG, needs an Apple signature) come later |

The port stays the same between starts, with a fallback when it is taken: a new origin would lose the browser's local settings.

### Updates

Window, server and UI are replaced together ([electron-updater](https://www.electron.build/docs/features/auto-update), GitHub Releases). The app downloads in the background and offers a restart, never during a turn. Before the first migration of a new version it backs up the database, because an older version cannot safely read a migrated one. If the start fails, it offers to restore the backup.

### Signature

| Way | Cost | Warning on install | Use |
| --- | --- | --- | --- |
| Unsigned | None | Strong SmartScreen warning | Test releases only |
| [SignPath Foundation](https://signpath.org/terms) | None | Possible until the app has a reputation | First choice, if they accept the project |
| [Microsoft Store (MSIX)](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options) | None | None | Second step |

SignPath asks for OSI licenses for all parts and for a project already released in the form to be signed. The Architect (CC BY-NC) is therefore loaded from the catalog, and the other media need a question to SignPath first.

## Docker images

Each release publishes an image for amd64 and arm64 to the GitHub Container Registry. `docker-compose.yml` uses it, so setup and update need neither a Git checkout nor a build. Building from source stays possible.

## Order

1. [#399](https://github.com/jschm42/taleweaver/issues/399) Server ready for packaging
2. [#400](https://github.com/jschm42/taleweaver/issues/400) Windows app with installer
3. [#401](https://github.com/jschm42/taleweaver/issues/401) Updates with a backup
4. [#402](https://github.com/jschm42/taleweaver/issues/402) Signature

[#403](https://github.com/jschm42/taleweaver/issues/403) (Docker images) is independent of the desktop app.

## Open questions

- Does the desktop app sign the local user in automatically, or does it keep asking for the password?
- Playing on a phone needs access from the local network. A switch for that can follow later.
