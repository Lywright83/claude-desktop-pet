---
name: claude-desktop-pet
description: Install, run, and manage the Claude Desktop Pet — a floating pixel companion for Windows that reacts to Claude Code activity (idle, thinking, running, waiting), shows a notification card with the last response + an inline reply box, and has seasonal themes (e.g. soccer). Load when the user says "desktop pet", "claude pet", "install the pet", "pet companion", "make a pet", "the little guy", or wants a Codex/Petdex-style mascot on Windows. Pure-Python (tkinter), no third-party binaries, fully auditable.
---

# Claude Desktop Pet

A standalone Windows desktop companion: a small pixel critter that floats on top of
everything, reacts to what Claude Code is doing, and can wear seasonal themes.

## When to use this skill
- The user wants to **install** the pet → run `setup.ps1`.
- The user wants to **remove** it → run `uninstall.ps1`.
- The user wants to **change behavior** (size, colors, themes, states) → edit `claude_pet.py`.
- The user reports a **stray "pythonw" terminal/box** → they launched via a console
  Python or `cmd`; relaunch via the Desktop icon / `Wake Claude Pet.vbs` (uses `pythonw`).

## Install (Windows)
Requirements: Python 3.8+ with tkinter (the python.org installer includes it).

```powershell
cd claude-desktop-pet
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

This detects Python, builds the icon, creates a silent launcher + Desktop/Start-Menu
shortcuts, and wires the pet into Claude Code's global hooks
(`~/.claude/settings.json`, original backed up to `settings.json.petbak`).
**Restart Claude Code** afterward so the hooks engage.

## How it works
| Piece | Role |
|---|---|
| `claude_pet.py` | The pet: pixel sprite, 9 animation states, themes, skins, notification card, reply box, approval dot |
| `pet_session.py` | Persistent `claude` streaming session powering the card's live reply box |
| `set_pet_state.py` | Hooks call this to set the current state (writes `pet_state.txt`) |
| `pet_notify.py` | Stop hook calls this to write the last response → `pet_message.json` (the card) |
| `pet_approve.py` | Opt-in PreToolUse hook for the approval green-dot (writes `pet_approval.json`, blocks for the click) |
| `install_hooks.py` / `uninstall_hooks.py` | Wire/unwire the global Claude Code hooks (`--approvals` enables the gate) |
| `setup.ps1` / `uninstall.ps1` | Installer / uninstaller |
| `make_icon.py` | Generates `claude_pet.ico` from the sprite (no Pillow needed) |

**State mapping (Claude Code hooks → pet):** UserPromptSubmit→review, Pre/PostToolUse→running,
Notification→waiting, Stop→auto + populate the notification card.

**Notification card:** shows the conversation title + last response with a green check.
The inline Reply box opens a **live** conversation — `pet_session.py` spawns a persistent
`claude --input-format stream-json --output-format stream-json` child bound to the chat, so
replies keep context across turns (falls back to `claude -p -r` if the live session won't
start). The card also has collapse (▾) and hide (✕) controls.

**Approval green-dot (opt-in):** run `python install_hooks.py --approvals`. A blocking
`PreToolUse` hook (`pet_approve.py`) on risky tools (Bash/Write/Edit/MCP/WebFetch) raises a
green dot over the pet; clicking **Allow/Decline** returns the permission decision to Claude
Code. Requests are **queued** (per-session `pet_approvals/<id>.req`): the dot shows a count
when several are pending and the pet self-cleans orphans from sessions that died. Waits up to
`CLAUDE_PET_APPROVAL_TIMEOUT` sec (default 1800) then falls back to the normal prompt. Off by
default. The installer wires it **globally** — on a busy multi-agent machine, instead drop
the same `PreToolUse` block into a single project's `.claude/settings.json` so only the chats
you actively drive raise the dot (avoids a fleet-wide flood).

**Skins (optional):** animated GIF mascot packs in `skins/<name>/gif/<state>.gif`
(192×208) or `CLAUDE_PET_SKINS_DIR`; pick via right-click → Skin. Coral critter is default.

## Interactions
left-click = open/focus Claude app · drag = move · double-click = hop ·
right-click = menu (Theme, preview state, follow Claude, center, quit) · Esc = quit

## Config knobs (top of `claude_pet.py`)
- `SCALE` — pet size · `C` — colors (Claude coral `#D97757`)
- Env overrides: `CLAUDE_PET_CLAUDE_EXE`, `CLAUDE_PET_PROJECT_DIR`, `CLAUDE_PET_APP_AUMID`
- Themes saved in `theme.txt` (`soccer` | `none`); add new ones in the `frame()` / theme logic.
