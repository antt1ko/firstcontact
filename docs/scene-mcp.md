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
| Confirm a pending site, move or texture | Enter with an empty prompt |
| Cancel a proposal | Esc |
| Undo across pins | Cmd+Z or Ctrl+Z |
| Redo | Cmd+Shift+Z or Ctrl+Shift+Z |
| Save offline | F6 and Save .map.json. This writes the map in this checkout. |

Quick phrases run locally without a provider. Try “make this brick and 3 m
tall”, “a bit lower”, “waist high”, “more leaves”, “lower branches”, “wider
branches”, “different grass” or “ferns”. Pin the trunk to reshape a crown.
Foliage and decorative props stay passable. Wall edits change both visuals
and collision. Heights are absolute, anchored at the base, from 0.25 to 12 m.

## Edit the vicinity

Try “Somewhere in this vicinity, add a new building.” You don't have to hit
the exact spot. The editor searches for a flat site up to 16 m away, starting
in the direction you face. A green outline shows a 6 × 6 m brick guardhouse
with an open entrance, two windows and a roof. Check the site, then press
Enter again to build it. Walk inside or pin an individual wall to edit it.

Try “Add a chair”, confirm, then “Move the chair 50 cm to the left.”
Left and right follow the horizontal camera direction at pin time. All six
pieces and their collision move together. If several chairs are nearby, aim
at one or specify its seat index through MCP. Placement is currently for
native maps with flat ground. Maps with a collision triangle mesh are excluded.

The F7 history shows the current step and nearby changes. Use undo and redo
repeatedly to move through up to 64 changes, including edits made at other
pins. A new accepted change drops the redo branch. The history lasts for
the editing session. Saving stores the map, never the undo stack. F6 has its
own undo stack. Switching between F6 geometry edits and F7 starts fresh history.

## Give the agent context

1. Call `current_view` for the live map, revision, feet, camera, direction and
   nearest hit. Use `pin_view` to capture a stable selection.
2. Call `inspect_vicinity` for the closest 24 eligible solids and 24 model
   anchors within 18 m of that pin. The result includes model names, GLB
   filenames, transforms and the map's visual scene when present. Anchors
   can be far from part of a large mesh. Objects baked into GLBs remain
   read-only. Only separately tagged chairs support movement.
3. Use `preview_nearby` or `preview_move_chair`. Left 50 cm means
   `right_m=-0.5`. Check the proposed site before using `confirm_preview`.
   Always use the newest selection number. An in-game confirmation also
   advances it.
4. Read `timeline.steps` and `timeline.cursor` from `inspect_selection`.
   The cursor counts applied edits. Call `step_history` with `undo` or
   `redo` to move one step. The older `undo_preview` checks the pin too.

## Use a generated texture

Pin an editable wall and ask an image-capable agent to generate an original,
seamless square tile. The agent generates the image separately and puts a PNG
or JPEG in `~/FirstContactTextures/` on the Mac. Create this folder if missing.
For example, ask the agent to make weathered red brick, save it as
`brick.png`, and call `prepare_wall_texture` with that filename.

This stages the tile locally. Review the source image before confirming in
F7 or calling `confirm_preview`. The bridge center-crops and re-encodes
the image as a JPEG up to 512 × 512 pixels and 21 KB. Only that tile goes
into the map. It repeats every two metres across the selected solid and
keeps its existing collision material. Choosing a stock material removes
the override. Use up to twelve custom walls per map. Players joining later
receive the same tiles. Only share images you can distribute.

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
> preview_details. For vicinity requests inspect_vicinity first, then use
> preview_nearby or preview_move_chair and let me confirm. Use ask_designer if uncertain. Never re-pin or retry a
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
