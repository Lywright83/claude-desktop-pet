"""
Wire (or re-wire) the Claude Desktop Pet hooks into the user's global Claude Code
settings (~/.claude/settings.json). Backs up the original first.

Run by setup.ps1, but safe to run directly:  python install_hooks.py
"""
import os
import sys
import json
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(os.path.expanduser("~"), ".claude", "settings.json")
PY = sys.executable or "python"


def cmd(script, arg=""):
    c = '"%s" "%s"' % (PY, os.path.join(HERE, script))
    if arg:
        c += " " + arg
    return {"type": "command", "command": c}


def main():
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    cfg = {}
    if os.path.exists(SETTINGS):
        shutil.copyfile(SETTINGS, SETTINGS + ".petbak")
        try:
            with open(SETTINGS, "r", encoding="utf-8") as fh:
                cfg = json.load(fh)
        except (ValueError, OSError):
            cfg = {}

    cfg["hooks"] = {
        "UserPromptSubmit": [{"hooks": [cmd("set_pet_state.py", "review")]}],
        "PreToolUse": [{"matcher": "*", "hooks": [cmd("set_pet_state.py", "running")]}],
        "PostToolUse": [{"matcher": "*", "hooks": [cmd("set_pet_state.py", "running")]}],
        "Notification": [{"hooks": [cmd("set_pet_state.py", "waiting")]}],
        "Stop": [{"hooks": [cmd("set_pet_state.py", "auto"), cmd("pet_notify.py")]}],
    }

    with open(SETTINGS, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2, ensure_ascii=False)
    print("Wired Claude Code hooks ->", SETTINGS)
    if os.path.exists(SETTINGS + ".petbak"):
        print("Backup saved ->", SETTINGS + ".petbak")


if __name__ == "__main__":
    main()
