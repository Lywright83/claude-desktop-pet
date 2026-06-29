"""
PreToolUse approval hook for the Claude Pet (Codex-parity green dot).

Claude Code runs this BEFORE approval-worthy tools (scoped in settings.json to
Bash/Write/Edit/MultiEdit/NotebookEdit/WebFetch/mcp__*). It writes
pet_approval.json so the pet raises a green dot above its head, then BLOCKS
waiting for the click written to pet_approval_response.txt as "<id> allow|deny".

Per the CEO: NO timeout - the agent waits until you decide. The only ceiling is
Claude Code's own per-hook `timeout` in settings.json (set high there); if that
fires, this hook returns nothing and Claude falls back to the normal prompt, so
the agent never hangs permanently and nothing is auto-approved.

Only gates in normal interactive ("default") permission mode. In
acceptEdits / bypassPermissions / plan / etc. it stays out of the way (exit 0,
no output -> Claude's normal flow), matching what you'd expect from those modes.

stdin  (from Claude Code): {tool_name, tool_input, permission_mode, ...}
stdout (decision):
  {"hookSpecificOutput":{"hookEventName":"PreToolUse",
                         "permissionDecision":"allow"|"deny",
                         "permissionDecisionReason":"..."}}
"""
import os
import sys
import json
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
REQ = os.path.join(HERE, "pet_approval.json")
RESP = os.path.join(HERE, "pet_approval_response.txt")
STATE = os.path.join(HERE, "pet_state.txt")

POLL = 0.25
# How long to wait for the click before falling through to Claude Code's normal
# prompt (seconds). Safe default of 5 min so a forgotten click never deadlocks
# the agent -- raise it (or set very high) if you want "wait indefinitely".
# IMPORTANT: with multiple concurrent Claude Code sessions sharing one pet, a
# long/disabled timeout can stall sessions whose request is superseded; keep it
# modest unless you run a single interactive session.
MAX_WAIT = int(os.environ.get("CLAUDE_PET_APPROVAL_TIMEOUT", "300"))


def _detail(tool_input):
    """A short, human-readable summary of what the tool wants to do."""
    if not isinstance(tool_input, dict):
        return ""
    for k in ("command", "file_path", "path", "url", "pattern", "query"):
        if tool_input.get(k):
            v = str(tool_input[k])
            return v if len(v) <= 200 else v[:197] + "..."
    try:
        v = json.dumps(tool_input)
    except Exception:
        v = str(tool_input)
    return v[:200]


def _emit(decision, reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": reason,
    }}))


def main():
    raw = "" if sys.stdin.isatty() else sys.stdin.read()
    try:
        data = json.loads(raw) if raw.strip() else {}
    except Exception:
        data = {}

    # Only intercept normal interactive mode; let other modes run untouched.
    mode = (data.get("permission_mode") or "default").lower()
    if mode != "default":
        return 0

    tool = data.get("tool_name", "Tool")
    detail = _detail(data.get("tool_input"))
    rid = uuid.uuid4().hex

    # Clear any stale click, raise the dot.
    try:
        if os.path.exists(RESP):
            os.remove(RESP)
    except OSError:
        pass
    try:
        with open(REQ, "w", encoding="utf-8") as fh:
            json.dump({"id": rid, "pending": True, "tool": tool,
                       "detail": detail, "ts": time.time()}, fh)
    except OSError:
        return 0          # can't reach the pet -> fall through to normal prompt
    try:
        with open(STATE, "w", encoding="utf-8") as fh:
            fh.write("waiting")
    except OSError:
        pass

    # Block until the pet writes our decision (or the hook timeout kills us).
    decision = None
    waited = 0.0
    while waited < MAX_WAIT:
        try:
            with open(RESP, "r", encoding="utf-8") as fh:
                line = fh.read().strip()
        except OSError:
            line = ""
        if line.startswith(rid):
            parts = line.split()
            decision = parts[1] if len(parts) > 1 else "deny"
            break
        time.sleep(POLL)
        waited += POLL

    # Drop the dot.
    try:
        with open(REQ, "w", encoding="utf-8") as fh:
            json.dump({"id": rid, "pending": False, "ts": time.time()}, fh)
    except OSError:
        pass
    try:
        if os.path.exists(RESP):
            os.remove(RESP)
    except OSError:
        pass

    if decision == "allow":
        _emit("allow", "Approved via Claude Pet")
    elif decision == "deny":
        _emit("deny", "Declined via Claude Pet")
    # else: hit the ceiling -> no output, Claude shows its normal prompt
    return 0


if __name__ == "__main__":
    sys.exit(main())
