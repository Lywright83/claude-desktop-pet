"""
Build the notification card payload for the pet.

Called by the Claude Code `Stop` hook. Reads the hook JSON on stdin (which
includes `transcript_path`), pulls the last assistant message + a title from the
first user message, and writes pet_message.json next to this file. The pet shows
that as a notification card.

Falls back to the most-recent transcript if stdin has no transcript_path, so it
can also be run/tested standalone.
"""
import os
import sys
import json
import glob
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "pet_message.json")


def _text_from_content(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for p in content:
            if isinstance(p, dict) and p.get("type") == "text":
                parts.append(p.get("text", ""))
        return "\n".join(t for t in parts if t).strip()
    return ""


def _role(obj):
    return obj.get("type") or obj.get("role") or (obj.get("message", {}) or {}).get("role")


def find_transcript():
    # 1) from hook stdin
    try:
        data = sys.stdin.read()
        if data.strip():
            payload = json.loads(data)
            tp = payload.get("transcript_path")
            if tp and os.path.exists(tp):
                return tp
    except Exception:
        pass
    # 2) most recent transcript for this project
    base = os.path.expanduser("~/.claude/projects")
    files = glob.glob(os.path.join(base, "**", "*.jsonl"), recursive=True)
    if not files:
        return None
    return max(files, key=os.path.getmtime)


def parse(transcript):
    last_assistant = ""
    first_user = ""
    with open(transcript, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            msg = obj.get("message", obj)
            role = _role(obj)
            txt = _text_from_content(msg.get("content", msg.get("text", "")))
            if not txt:
                continue
            if role == "user" and not first_user and not txt.startswith("<"):
                first_user = txt
            if role == "assistant":
                last_assistant = txt
    return first_user, last_assistant


def title_from(first_user):
    if not first_user:
        return "Claude"
    t = " ".join(first_user.split())
    return (t[:42] + "…") if len(t) > 43 else t


def main():
    transcript = find_transcript()
    if not transcript:
        return
    first_user, last_assistant = parse(transcript)
    if not last_assistant:
        return
    session_id = os.path.splitext(os.path.basename(transcript))[0]
    payload = {
        "title": title_from(first_user),
        "text": last_assistant,
        "session_id": session_id,
        "done": True,
        "ts": time.time(),
    }
    try:
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
    except OSError:
        pass


if __name__ == "__main__":
    main()
