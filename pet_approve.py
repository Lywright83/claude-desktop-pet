"""
PreToolUse approval hook for the Claude Pet (Codex-parity green dot) - QUEUED.

Claude Code runs this BEFORE approval-worthy tools (scoped in settings.json to
Bash/Write/Edit/MultiEdit/NotebookEdit/WebFetch/mcp__*). Each invocation - from
ANY concurrent Claude Code session - drops its OWN request file in
pet_approvals/<id>.req, so many agents can be gated at once and funnel through
the SINGLE pet (one dot with a count badge, decided one at a time). No shared
file, so no write races.

It then BLOCKS until the pet writes pet_approvals/<id>.resp ("allow"/"deny").
Finite ceiling CLAUDE_PET_APPROVAL_TIMEOUT (default 1800s = 30 min): if it
elapses, the hook returns nothing and Claude falls back to its normal prompt, so
the agent never hangs and nothing is auto-approved.

Only gates in normal interactive ("default") permission mode; acceptEdits /
bypassPermissions / plan / etc. pass straight through (exit 0, no output).

stdin  (Claude Code): {tool_name, tool_input, permission_mode, ...}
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
APPROVAL_DIR = os.path.join(HERE, "pet_approvals")
STATE = os.path.join(HERE, "pet_state.txt")

POLL = 0.25
# Finite wait for the click before falling back to the normal prompt (seconds).
MAX_WAIT = int(os.environ.get("CLAUDE_PET_APPROVAL_TIMEOUT", "1800"))


def _detail(tool_input):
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

    if (data.get("permission_mode") or "default").lower() != "default":
        return 0

    tool = data.get("tool_name", "Tool")
    detail = _detail(data.get("tool_input"))
    rid = uuid.uuid4().hex
    try:
        os.makedirs(APPROVAL_DIR, exist_ok=True)
    except OSError:
        return 0          # can't reach the pet -> normal prompt
    req = os.path.join(APPROVAL_DIR, rid + ".req")
    resp = os.path.join(APPROVAL_DIR, rid + ".resp")

    try:
        with open(req, "w", encoding="utf-8") as fh:
            json.dump({"id": rid, "tool": tool, "detail": detail,
                       "ts": time.time()}, fh)
    except OSError:
        return 0
    try:
        with open(STATE, "w", encoding="utf-8") as fh:
            fh.write("waiting")
    except OSError:
        pass

    decision = None
    waited = 0.0
    while waited < MAX_WAIT:
        try:
            with open(resp, "r", encoding="utf-8") as fh:
                decision = fh.read().strip().lower()
            if decision:
                break
        except OSError:
            pass
        time.sleep(POLL)
        waited += POLL

    for f in (req, resp):
        try:
            os.remove(f)
        except OSError:
            pass

    if decision == "allow":
        _emit("allow", "Approved via Claude Pet")
    elif decision == "deny":
        _emit("deny", "Declined via Claude Pet")
    # else: timed out -> normal prompt
    return 0


if __name__ == "__main__":
    sys.exit(main())
