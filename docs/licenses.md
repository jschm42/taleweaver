# Third-party licenses

TaleWeaver's own code is under the [MIT License](../LICENSE), adventures are under [CC BY-NC 4.0](../LICENSE-CC-BY-NC-4.0). A packaged version (Docker image, installer) also contains other people's software, whose licenses require that their texts come along.

## The license file

`npm run build` writes `third-party-licenses.txt` next to `index.html`, with the license texts of all npm packages in the web app and of the fonts. The Docker build adds the Python packages:

```bash
python scripts/third_party_notices.py --append frontend_dist/third-party-licenses.txt
```

Every other packaged version must run the same command with the Python environment it ships. Users find the file in the **About** dialog. The development server has no such file, so the link is missing there.

Debian packages of the Docker base image keep their texts in `/usr/share/doc/*/copyright`.

The Dockerfile builds in stages: the compiler and Poetry stay in a build stage, so the final image only holds what the server needs at runtime.

## Adding a dependency

Before you add a package, check what is inside its prebuilt files, not only the license it declares. Example: `faster-whisper` is MIT, but it pulled in FFmpeg with x264 and x265 (GPL) and proprietary Intel and NVIDIA libraries. TaleWeaver therefore uses whisper.cpp through `pywhispercpp`.

CI runs this check, which fails on GPL licenses, on known GPL or proprietary libraries inside a package, and on missing license texts:

```bash
poetry run python scripts/third_party_notices.py --check
```

It only sees the packages for the system it runs on. Look at the Windows files of a new package yourself.

When a package ships no license text, add it:

- Python: `licenses/<package>.txt`
- npm: `frontend/vite-plugins/licenses/<package>.txt`, with `/` written as `__`. The build stops when a text is missing.
