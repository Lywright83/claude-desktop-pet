"""
PetSession - a persistent, LIVE Claude Code conversation the pet owns.

This is "Door B" from the get-past-the-wall research. Instead of spending a
fresh one-shot `claude -p -r` query for every reply (no live context, a new
query each time), the pet spawns ONE long-lived child process:

    claude -p --input-format stream-json --output-format stream-json --verbose [--resume <id>]

owns its stdin/stdout, pushes user turns in as stream-json lines, and reads the
assistant/result events back out live. That makes the reply box a real two-way
conversation that keeps context across messages.

Schemas (verified against the Claude Code / Agent SDK docs, 2026-06-29):
  - stdin user turn :  {"type":"user","message":{"role":"user","content":"<text>"}}
  - stdout events   :  {"type":"system","subtype":"init","session_id":...}
                       {"type":"assistant","message":{"content":[{"type":"text","text":...}]}}
                       {"type":"result","result":"<final text>", ...}

Usage (drive from a worker thread - send() blocks until the turn's result):
    s = PetSession(claude_exe, cwd, resume_id=session_id)
    s.start()
    answer = s.send("hello")
    s.close()
"""

import os
import json
import queue
import threading
import subprocess

# Windows: spawn the child with no flashing console window.
_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _text_from_msg(message):
    """Pull the text out of an assistant message's content (str or block list)."""
    content = message.get("content", "")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [p.get("text", "") for p in content
                 if isinstance(p, dict) and p.get("type") == "text"]
        return "\n".join(t for t in parts if t).strip()
    return ""


class PetSession:
    """One persistent `claude` streaming child process = one live conversation."""

    def __init__(self, claude_exe, cwd, resume_id=None):
        self.exe = claude_exe
        self.cwd = cwd
        self.resume_id = resume_id
        self.session_id = resume_id
        self.proc = None
        self._alive = False
        self._lock = threading.Lock()        # serialize turns
        self._results = queue.Queue()         # one item per completed turn
        self._reader = None

    # -- lifecycle ----------------------------------------------------------
    def start(self):
        args = [self.exe, "-p",
                "--input-format", "stream-json",
                "--output-format", "stream-json",
                "--verbose"]
        if self.resume_id:
            args += ["--resume", self.resume_id]
        self.proc = subprocess.Popen(
            args, cwd=self.cwd,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            creationflags=_CREATE_NO_WINDOW,
        )
        self._alive = True
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()
        return self

    @property
    def alive(self):
        return self._alive and self.proc is not None and self.proc.poll() is None

    def _read_loop(self):
        """Accumulate assistant text per turn; push the final text on `result`."""
        buf = []
        try:
            for line in self.proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    evt = json.loads(line)
                except json.JSONDecodeError:
                    continue
                etype = evt.get("type")
                if etype == "system" and evt.get("subtype") == "init":
                    sid = evt.get("session_id")
                    if sid:
                        self.session_id = sid
                elif etype == "assistant":
                    txt = _text_from_msg(evt.get("message", {}))
                    if txt:
                        buf.append(txt)
                elif etype == "result":
                    final = (evt.get("result") or "\n".join(buf)).strip() or "(no response)"
                    buf = []
                    self._results.put(final)
        except Exception:
            pass
        self._alive = False
        self._results.put(None)               # unblock any waiter on exit

    # -- conversation -------------------------------------------------------
    def send(self, text, timeout=300):
        """Send one user turn; block until that turn's result. Thread-safe."""
        if not self.alive:
            return "(session not running)"
        line = json.dumps({"type": "user",
                           "message": {"role": "user", "content": text}})
        with self._lock:
            try:
                self.proc.stdin.write(line + "\n")
                self.proc.stdin.flush()
            except Exception as exc:
                self._alive = False
                return "Reply failed: " + str(exc)
            try:
                res = self._results.get(timeout=timeout)
            except queue.Empty:
                return "(timed out waiting for reply)"
        if res is None:
            self._alive = False
            return "(session ended)"
        return res

    def close(self):
        self._alive = False
        try:
            if self.proc:
                if self.proc.stdin:
                    try:
                        self.proc.stdin.close()
                    except Exception:
                        pass
                self.proc.terminate()
        except Exception:
            pass
