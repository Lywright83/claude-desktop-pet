"""
Tiny helper: write one state word into pet_state.txt next to this file.
Used by Claude Code hooks to tell the pet what the agent is doing.

Usage:  python set_pet_state.py <state>
        states: idle waiting running review waving jumping
                running-right running-left failed auto
"""
import os
import sys

VALID = {
    "idle", "waiting", "running", "review", "waving", "jumping",
    "running-right", "running-left", "failed", "auto",
}

state = (sys.argv[1] if len(sys.argv) > 1 else "auto").strip().lower()
if state not in VALID:
    state = "auto"

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pet_state.txt")
try:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(state)
except OSError:
    pass  # never let a pet hook break the agent
