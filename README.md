# 🟠 Claude Desktop Pet

A tiny pixel companion for **Windows** that floats on top of everything and **reacts to
what [Claude Code](https://claude.com/claude-code) is doing** — thinking, running tools,
waiting on you, idling. It pops a notification card with Claude's latest response (and an
inline reply box), and wears seasonal themes like ⚽ soccer.

Pure Python (`tkinter`). **No third-party binaries, no telemetry, no account** — every line
is yours to read. Inspired by the Codex / [Petdex](https://github.com/crafter-station/petdex)
pets, rebuilt as an original, fully-auditable tool for Windows (where the official Petdex
desktop app isn't available).

> Precision First — We Handle Technology With Precision.

## Features
- 🐾 Floating, always-on-top pixel critter — drag it anywhere
- 🔄 Reacts to Claude Code via hooks: **review · running · waiting · idle**
- 💬 Notification card with the last response + **inline reply** (resumes the same chat)
- ⚽ Seasonal **themes** (soccer included; easy to add more)
- 🖱️ Left-click opens the Claude app · double-click for a happy hop · right-click menu
- 🚀 One-click launch (Desktop + Start Menu shortcuts), silent — no console window

## Requirements
- Windows 10/11
- Python 3.8+ **with tkinter** (the [python.org](https://python.org) installer includes it)
- Claude Code (for the activity reactions; the pet runs fine without it too)

## Install
```powershell
git clone <your-repo-url> claude-desktop-pet
cd claude-desktop-pet
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```
Then **restart Claude Code** so the hooks engage. Launch the pet from the new
**Desktop "Claude Pet"** icon.

The installer detects Python, builds the icon, creates a silent launcher + shortcuts, and
wires the pet into your global Claude Code hooks (`~/.claude/settings.json` — the original
is backed up to `settings.json.petbak`).

## Usage
| Action | Result |
|---|---|
| Left-click | Open / focus the Claude desktop app |
| Drag | Move the pet |
| Double-click | Happy hop |
| Right-click | Theme · preview state · follow Claude · center · quit |
| Esc | Quit |

## How it reacts to Claude Code
Hooks map session events to the pet:

| Claude Code event | Pet state |
|---|---|
| `UserPromptSubmit` | review (thinking) |
| `PreToolUse` / `PostToolUse` | running (working) |
| `Notification` | waiting |
| `Stop` | idle + populate the notification card |

The notification card's **Reply** box resumes the same conversation headlessly
(`claude -p -r <session_id>`) and shows the answer — works best when the chat window is
closed (Claude Code has no API to inject into a *live* session).

## Themes
Right-click → **Theme**. `soccer` drops a ball the pet kicks around between tasks; `none`
turns it off. The choice is saved in `theme.txt`. Adding seasonal themes (snow, fireworks,
hearts) is a small, self-contained change — PRs welcome.

## Configuration
Top of `claude_pet.py`: `SCALE` (size), `C` (colors). Environment overrides:
`CLAUDE_PET_CLAUDE_EXE`, `CLAUDE_PET_PROJECT_DIR`, `CLAUDE_PET_APP_AUMID`.

## Uninstall
```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```
Stops the pet, removes the shortcuts, and restores your original Claude Code settings.

## License
MIT — see [LICENSE](LICENSE).

## Credits
Concept inspired by [Petdex](https://github.com/crafter-station/petdex) (crafter-station)
and the Codex pets. This is an independent, original implementation — it uses no Petdex
code, binaries, or assets.
