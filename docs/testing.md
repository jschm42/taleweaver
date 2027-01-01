# Running the Tests

The full Python suite has about 4,100 tests and takes about one minute on four cores, because
`scripts/run_tests.py` spreads it over several processes (about three minutes in a
single process). For day-to-day work, run a suite or only the tests your change can affect; CI runs
the full suite on every pull request.

```bash
poetry run python scripts/run_tests.py list                  # suites, and test files in no suite
poetry run python scripts/run_tests.py run turn npc          # one or more suites
poetry run python scripts/run_tests.py run all               # the full suite
poetry run python scripts/run_tests.py affected              # tests for your branch's changes, committed or not
poetry run python scripts/run_tests.py affected --staged     # tests for the staged changes
poetry run python scripts/run_tests.py affected --dry-run    # only print the selection
poetry run python scripts/run_tests.py run core -- -x        # pytest options after `--`
```

## Speed

- **Parallel runs**: from 10 test files on, `run_tests.py` uses pytest-xdist with one process per
  core (at most 8). `-- -n 0` runs everything in one process, e.g. for `--pdb`. Plain
  `poetry run pytest tests/test_x.py` stays a single process and is fine for a few files.
- **Empty database per test**: `tests/conftest.py` creates the schema once per process and loads
  that image before every test instead of creating and dropping all tables.
- **Cheap password hashes**: tests hash with 1,000 rounds instead of the production strength.
- **Own data directory**: every test process gets a temporary `DATA_DIR` and database, so tests
  never touch your real `data/` folder or each other's files. Provider API keys from the shell or
  `.env` are blanked.

Tests must therefore not depend on another test file having run, and the ids of parametrized
tests must be the same in every process (pass `ids=` when a value is random or encrypted).

## Suites

Suites are defined in [`tests/suites.toml`](../tests/suites.toml). Each suite has:

- `tests`: file-name globs inside `tests/`. A file may sit in several suites.
- `sources`: repo-relative path globs (`*` also matches `/`). A change to a matching file
  selects the whole suite.

| Suite | Covers |
| --- | --- |
| `core` | The critical paths (game loop, guardrails, security, lifecycle, manifest round trip); also the fallback for changes no suite covers |
| `security` | Path security, session ownership, auth, keys, script sandbox |
| `turn` | Turn pipeline: Pass 1/1.5/2, guardrails, narration, quests, clock |
| `items` | Items, containers, switches, exits, crafting |
| `npc` | NPCs, companions, memory, conversations, talents |
| `combat` | Combat rules, encounters, party in combat |
| `scripting` | Scripting engine, `tw` API, triggers, sequence scripts |
| `world` | World generation, blueprints, manifests, validation, AI fix |
| `editor` | Adventure editor routes |
| `adventures` | Library, import/export, sessions, saves, maps |
| `agent` | Play-Agent |
| `llm` | LLM providers, routing, model tests, server settings, setup |
| `media` | Images, ComfyUI, audio, TTS, voices, STT |
| `tooling` | Developer scripts |
| `mcp` | MCP server settings, access tokens, OAuth/OIDC and protocol handlers |
| `cards` | Talewyrd card and dice game |

**A new test file must be added to a suite.** `tests/test_run_tests_selection.py` fails
while a test file is in no suite or a backend module is in no suite's `sources` area
(a small remainder is tolerated).

## What `affected` selects

| Change | Runs |
| --- | --- |
| A test file | That file |
| A source file (`backend/`, `scripts/`, `alembic/`) | The suites whose `sources` match it (else `core`), the tests that import it directly, and the tests whose name contains the module name (`engine/turn/guardrails/handovers.py` → `test_item_handovers.py`) |
| `tests/conftest.py`, test helpers, `pytest.ini`, `pyproject.toml`, `poetry.lock` | The full suite |
| `frontend/` | The frontend tests (`npm --prefix frontend test`) |
| Docs and other files | Nothing |

The import check only follows **direct** imports. Following them transitively would select
most of the suite, because the turn pipeline and `backend.main` import nearly everything.
The suites cover the area around a change instead. The selection is a fast check before
opening a pull request, not a replacement for the full suite.

## CI: the gate before a merge

Every pull request into `main` runs [`.github/workflows/ci.yml`](../.github/workflows/ci.yml):

| Job | Runs |
| --- | --- |
| `backend-lint-test` | Ruff on all of `backend/`, `tests/` and `scripts/` (`scripts/lint.py`: format check and lint), mypy on the packages listed under `[tool.mypy] files` in `pyproject.toml` (`poetry run mypy`), the full pytest suite |
| `frontend-test` | `npm ci`, `npm run lint:check` (Workbench UI check and ESLint, no warnings allowed), `npm run typecheck` (vue-tsc), `npm test`, `npm run build` |

A failing job fails the check. Every step is blocking: Ruff and ESLint check the whole code base,
not only the changed files, so a finding anywhere fails the build. mypy is strict for the listed
packages only (for now `backend/engine/rules` and `backend/engine/characters`); add a package to
the list once it type-checks cleanly. `poetry run mypy backend` still shows the state of the
whole backend.

Run the same checks locally before pushing:

```bash
poetry run python scripts/lint.py      # Ruff format check + lint (add --fix to fix)
poetry run mypy                        # the strict packages
cd frontend && npm run lint:check && npm run typecheck
``` A branch ruleset on `main` (Settings → Rules → Rulesets)
makes both jobs required status checks, so a pull request can only be merged when they
pass.

## Git hooks

`setup.ps1` / `setup.sh` link the hooks; with a manual setup run:

```bash
git config core.hooksPath .githooks
```

- `pre-commit` runs Ruff on the staged Python files.
- `pre-push` is **opt-in**: it runs `affected` for the pushed commits and blocks the push on
  failures only when `TW_PRE_PUSH_TESTS=1` is set. Without it the hook does nothing, because
  CI checks every pull request anyway.
