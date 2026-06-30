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


def cmd(script, arg="", timeout=None):
    c = '"%s" "%s"' % (PY, os.path.join(HERE, script))
    if arg:
        c += " " + arg
    d = {"type": "command", "command": c}
    if timeout is not None:
        d["timeout"] = timeout
    return d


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

    # Approval green-dot is OPT-IN (pass --approvals). It gates risky tools with
    # a blocking PreToolUse hook; with multiple concurrent Claude Code sessions
    # sharing one pet it can stall a session whose request is superseded, so it
    # is off by default. The per-hook timeout (600s) plus pet_approve.py's own
    # CLAUDE_PET_APPROVAL_TIMEOUT (default 300s) guarantee it falls back to the
    # normal prompt instead of hanging.
    approvals = "--approvals" in sys.argv
    pre = []
    if approvals:
        pre.append({
            "matcher": "Bash|Write|Edit|MultiEdit|NotebookEdit|WebFetch|mcp__.*",
            "hooks": [cmd("pet_approve.py", timeout=1920)],   # > MAX_WAIT (1800s)
        })
    pre.append({"matcher": "*", "hooks": [cmd("set_pet_state.py", "running")]})

    cfg["hooks"] = {
        "UserPromptSubmit": [{"hooks": [cmd("set_pet_state.py", "review")]}],
        "PreToolUse": pre,
        "PostToolUse": [{"matcher": "*", "hooks": [cmd("set_pet_state.py", "running")]}],
        "Notification": [{"hooks": [cmd("set_pet_state.py", "waiting")]}],
        "Stop": [{"hooks": [cmd("set_pet_state.py", "auto"), cmd("pet_notify.py")]}],
    }

    with open(SETTINGS, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2, ensure_ascii=False)
    print("Wired Claude Code hooks ->", SETTINGS)
    print("Approval green-dot:", "ENABLED (--approvals)" if approvals else "off (run with --approvals to enable)")
    if os.path.exists(SETTINGS + ".petbak"):
        print("Backup saved ->", SETTINGS + ".petbak")


if __name__ == "__main__":
    main()
