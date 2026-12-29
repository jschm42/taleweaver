# Create Adventures with AI Agents

TaleWeaver ships two ways for coding agents to design, modify, and package complete adventures from the terminal or IDE: **agent skills** that teach the agent TaleWeaver's formats, and an **MCP server** built into the backend that lets the agent work on your running TaleWeaver directly. Use them together: for example, ask Claude Code to *"design a haunted lighthouse mystery with three chapters and import it"*, and it writes the blueprint with the skill and builds, validates, and illustrates the adventure through MCP.

## Agent Skills

```bash
# Equip Claude Code with all TaleWeaver authoring skills
npx github:jschm42/taleweaver --all /path/to/project --format claude

# Or install for Antigravity / Cursor (.agents/skills/)
npx github:jschm42/taleweaver --all /path/to/project --format antigravity
```

With these skills installed, your agent can:
- Generate valid, structured blueprints (`taleweaver-adventure-concept-creator`).
- Build and import a complete adventure with scripts, validation, and visuals against a running server (`taleweaver-adventure-builder`).
- Apply atomic JSON change sets and sandbox-tested scripts to existing adventures (`taleweaver-adventure-editor`).
- Validate room reachability, locks, and progression logic before release.

See the [skills installer guide](skills-installer.md) for single-skill installs and other layouts.

## MCP Server

The backend serves a [Model Context Protocol](https://modelcontextprotocol.io/) endpoint at `/mcp`. Enable it in **Admin → System → MCP Server**, create a token, and connect your agent:

```bash
claude mcp add --transport http taleweaver http://127.0.0.1:8000/mcp \
  --header "Authorization: Bearer tw_mcp_<your-token>"
```

Depending on the feature groups you enable, the agent can browse your adventure library, inspect sessions, validate blueprints, apply change sets, import manifests, run the World-Builder and Region Builder, and render images and audio server-side. The endpoint is off by default, every token is scoped to one user, and editing, generation, and deletes are separate opt-ins. See the [MCP server guide](mcp-server.md) for the generic client config (Cursor, Claude Desktop, ...), HTTPS / Docker setups, and the full tool list.
