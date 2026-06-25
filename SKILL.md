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
| `claude_pet.py` | The pet: pixel sprite, 9 animation states, themes, notification card, reply box |
| `set_pet_state.py` | Hooks call this to set the current state (writes `pet_state.txt`) |
| `pet_notify.py` | Stop hook calls this to write the last response → `pet_message.json` (the card) |
| `install_hooks.py` / `uninstall_hooks.py` | Wire/unwire the global Claude Code hooks |
| `setup.ps1` / `uninstall.ps1` | Installer / uninstaller |
| `make_icon.py` | Generates `claude_pet.ico` from the sprite (no Pillow needed) |

**State mapping (Claude Code hooks → pet):** UserPromptSubmit→review, Pre/PostToolUse→running,
Notification→waiting, Stop→auto + populate the notification card.

**Notification card:** shows the conversation title + last response with a green check.
The inline Reply box resumes the same conversation headlessly
(`claude -p -r <session_id> "<text>"`) and shows the answer — best when the chat window
is closed (Claude Code has no API to inject into a *live* session).

## Interactions
left-click = open/focus Claude app · drag = move · double-click = hop ·
right-click = menu (Theme, preview state, follow Claude, center, quit) · Esc = quit

## Config knobs (top of `claude_pet.py`)
- `SCALE` — pet size · `C` — colors (Claude coral `#D97757`)
- Env overrides: `CLAUDE_PET_CLAUDE_EXE`, `CLAUDE_PET_PROJECT_DIR`, `CLAUDE_PET_APP_AUMID`
- Themes saved in `theme.txt` (`soccer` | `none`); add new ones in the `frame()` / theme logic.
