# Contributing to TaleWeaver

Thanks for your interest in TaleWeaver! It is a private, non-commercial open-source project maintained in spare time, so a review can take a while. Bug reports, ideas, documentation fixes, code and adventures are all welcome.

## Where to go

| You want to | Go to |
| --- | --- |
| Ask a question or get help | [Discussions, Q&A](https://github.com/jschm42/taleweaver/discussions/categories/q-a) |
| Suggest an idea | [Discussions, Ideas](https://github.com/jschm42/taleweaver/discussions/categories/ideas), after a look at the [roadmap](ROADMAP.md) |
| Report a bug | [Issues](https://github.com/jschm42/taleweaver/issues) |
| Report a security problem | See [Security problems](#security-problems) |
| Share an adventure | The [taleweaver-adventures](https://github.com/jschm42/taleweaver-adventures#-adding-or-updating-an-adventure) repository |
| Change code or docs | A pull request, as described below |

## Reporting a bug

Search the existing issues first. A good report contains:

- what you did, what you expected and what happened instead,
- the TaleWeaver version or commit, your operating system, and whether you run it locally or with Docker,
- the AI provider and model, if the problem involves generated text, images or speech,
- the relevant log lines or a screenshot.

**Remove API keys, tokens, passwords and personal data** from logs, screenshots and exported sessions before you post them. Never attach your `.env` or your database.

### Security problems

Do not publish the details of a vulnerability in an issue, discussion or pull request. Open an issue that only says you found a security problem and would like a private contact, and wait for a reply.

## Contributing code

### 1. Agree on larger changes first

Small fixes can go straight to a pull request. For a new feature, a changed file format or a larger refactoring, please open an issue or discussion first. Check open issues and pull requests too, so that nobody builds the same thing twice. Issues labelled [`good first issue`](https://github.com/jschm42/taleweaver/labels/good%20first%20issue) or [`help wanted`](https://github.com/jschm42/taleweaver/labels/help%20wanted) are good starting points when there are any.

### 2. Set up your environment

Fork the repository, clone your fork and follow the [Manual Development Setup](README.md#manual-development-setup) in the README. It also enables the Git hooks. Then create a branch from `main`:

```bash
git switch -c fix/short-description
```

Start the servers with hot reload, each in its own terminal:

```bash
poetry run taleweaver-dev
cd frontend && npm run dev
```

### 3. Follow the project rules

[AGENTS.md](AGENTS.md) holds the engineering rules for people and coding agents alike; the detailed rules are in [.claude/rules/](.claude/rules/). The most important ones:

- Everything in the repository is written in **English**: code, comments, UI texts and docs.
- Keep modules small (target: under 400 lines) and nesting flat. Refactor instead of silencing complexity or security warnings with `# noqa`.
- A database schema change needs an Alembic migration.
- Update the affected docs in the same pull request, including the in-app Player Guide (`frontend/src/content/help/`) when visible behavior changes.
- An engine change must also reach the places that generate, import, export, validate and document the feature. AGENTS.md has the checklist.
- Add tests for new behavior and bug fixes. A new Python test file must be listed in a suite in `tests/suites.toml`.

### 4. Run the checks

```bash
# Backend
poetry run python scripts/lint.py                  # add --fix to fix findings
poetry run mypy
poetry run python scripts/run_tests.py affected    # tests for your branch's changes

# Frontend
cd frontend
npm run lint:check
npm run typecheck
npm test
npm run build
```

CI runs these checks and the full Python suite on every pull request; both jobs must pass before it can be merged. See [docs/testing.md](docs/testing.md) for the test suites.

### 5. Open a pull request

- Target `main` and keep the pull request to one topic.
- Use a [Conventional Commits](https://www.conventionalcommits.org/) title, for example `fix(tts): keep auto-speak preferences across settings saves`.
- Explain why the change is needed, what changes for players, authors or admins, and how you tested it. Link the issue (`Closes #123`).
- Add screenshots for UI changes, and point out migrations and breaking changes.

## Using AI tools

AI-assisted contributions are welcome. You are responsible for what you submit: read it, understand it, test it, and be ready to answer questions about it. Point your agent to [AGENTS.md](AGENTS.md).

## Images, audio and other assets

- Only add material you are allowed to share under the project's licenses.
- State the origin and license of new assets in [ASSETS.md](ASSETS.md).
- AI-generated images must carry the machine-readable provenance mark described in the [provenance rule](.claude/rules/ai-image-provenance.md). Do not remove existing provenance data or watermarks, and do not mark human-made images as AI-generated.

## License of your contribution

By contributing, you agree that your contribution is published under the license of the part it belongs to: the [MIT License](LICENSE) for code, documentation and app assets, and [CC BY-NC 4.0](LICENSE-CC-BY-NC-4.0) for adventures and their content. You keep the copyright to your work.
