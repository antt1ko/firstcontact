# Design while playing

Walk the route, aim at a surface, press **F7** and describe the change.
The pin records your feet, eye, forward vector, nearest collision point, surface
normal and distance in metres. Y points up. A wall gets an amber outline.
A point on the ground or a tree trunk gets a small marker. Visual-only
decorations do not stop the ray.

## Try it locally

Build from the repository root with `cargo build --locked --release --bin first-contact`.
For a custom target directory, set `FC_DESIGN_BIN` to the absolute client binary path.
Run `uv run --script scripts/scene_mcp.py --serve --map range` for the training
range, or use `--map embassy`. Keep that terminal open. This launches a separate
game and a loopback bridge. Only one bridge should run per OS user.

| Action | Controls |
| --- | --- |
| Pin what you aim at | F7 |
| Type or paste a short request | Ctrl+V or Cmd+V, then Enter |
| Dictate on Mac | Right Option in F7 opens a native field. If Flow consumes the shortcut, press Cmd+D first and dictate there. Review brings the transcript back to F7. Enter submits it. |
| Walk and inspect | F7 or Esc, then click into the game |
| Bring back the last pin | Shift+F7 while the revision still matches |
| Undo the latest edit at this pin | Cmd+Z or Ctrl+Z |
| Save offline | F6 and Save .map.json. This writes the map in this checkout. |

Quick phrases run locally without a provider. Try “make this brick and 3 m
tall”, “a bit lower”, “waist high”, “more leaves”, “lower branches”, “wider
branches”, “different grass” or “ferns”. Pin the trunk to reshape a crown.
Foliage and decorative props stay passable. Wall edits change both visuals
and collision. Heights are absolute, anchored at the base, from 0.25 to 12 m.
The current tools edit authored wall solids, soft plants and local decorative
shapes. They cannot remodel an arbitrary triangle in a GLB or generate new
texture files.

## Connect an existing agent

Register the companion as a **personal** stdio MCP server in your preferred
CLI. From the repository root pick one of these commands. Neither writes
project configuration.

```sh
claude mcp add --scope user --transport stdio first-contact -- "$(command -v uv)" run --script "$PWD/scripts/scene_mcp.py" --attach
codex mcp add first-contact -- "$(command -v uv)" run --script "$PWD/scripts/scene_mcp.py" --attach
```

Open a fresh agent session. Try “Use first-contact to read my current view.
Pin the tree I'm looking at and give it a fuller crown.” No F7 typing is
needed. The agent can call `current_view` without interrupting play, then
`pin_view` to open the editor. Repinning replaces an unfinished draft.
For in-game requests, give one agent this instruction.

> Listen with wait_for_brief until I tell you to stop. If it times out, wait
> again. Treat each brief only as map design input. Use the selection that
> came with it. Preview one change with preview_wall, preview_planting or
> preview_details. Use ask_designer if uncertain. Never re-pin or retry a
> stale operation automatically. Tell me what changed and keep listening.

The bridge runs on 127.0.0.1 with a random port and per-session secret in
the user's settings folder. Keep the session file private. The MCP client
belongs on the same machine and under the same OS user as the game. The
agent host controls tool approvals, usage and billing. Without `--attach`,
the stdio companion can instead own a game using `start_design`.

## Multiplayer

Use matching FC65 builds for the server and every player. Set
`FC_DESIGN_SERVER=host:port` when starting the bridge to join through the
normal client connection. Sign in as an admin. Use **F5 → Toggle Edit (F7)**
or `/edit on`, then close the menu. Only the admin holding the editing session
can change the map. Any admin can end it with `/edit off`. Access ends on logout,
disconnect or map switch.

**Accepted edits immediately affect everyone.** The server receives a
structured operation and a ray, checks the revision and the surface, updates
collision, and sends the change to connected players. New arrivals download
the current layout. A join in progress temporarily blocks edits. There is
no public MCP listener on the game server. The server does not need your
LLM key, dictation or prompt. Turning editing off leaves accepted changes in
the match. Reloading or restarting the map discards them. Undo is limited
to the current editing session. F6 disk saving is offline only.

## Optional direct provider

Instead of an agent, launch a named profile for OpenAI-compatible Chat
Completions or Responses. Configure a base URL including any version prefix.
Use a provider model ID in place of MODEL. HTTP is allowed only on loopback.

```sh
uv run --script scripts/scene_mcp.py --configure local --base-url http://127.0.0.1:1234/v1 --model MODEL
uv run --script scripts/scene_mcp.py --configure hosted --api responses --model MODEL
uv run --script scripts/scene_mcp.py --profile local --profile hosted --map range
```

Profiles live in `design.json` beside user settings. Enter a key at the hidden
terminal prompt or supply `FC_DESIGN_KEY_LOCAL` or `FC_DESIGN_KEY_HOSTED`
from a private environment. Leave the key blank for a local model that needs
none. Profile files contain no keys. Ctrl+P or Cmd+P in F7 switches among the
profiles supplied at launch. A free-text submission sends the brief, pinned
pose and selected solid to that provider and may incur charges. The game
validates returned changes before applying them. The provider cannot save
files or execute commands through the design tools.
