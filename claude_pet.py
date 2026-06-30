"""
Claude Desktop Pet - a standalone desktop companion for Windows.

A small pixel-art critter (Claude coral) that floats on top of everything, reacts to
what Claude Code is doing (via pet_state.txt, written by Claude Code hooks), and can
wear seasonal THEMES. The first theme is Soccer (FIFA): the pet kicks a ball around
the desktop. Themes are switchable + toggleable from the right-click menu.

Interactions:
    left-click   = open / focus the Claude desktop app
    drag         = move the pet
    double-click = happy hop
    right-click  = menu (Theme, preview state, follow Claude, center, quit)
    Esc          = quit

Run:  python claude_pet.py     (pure standard library, no install)
"""

import os
import json
import math
import time
import random
import threading
import subprocess
import tkinter as tk

from pet_session import PetSession

# ---------------------------------------------------------------------------
SCALE = 4
TRANSPARENT = "#FE00FE"
HERE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(HERE, "pet_state.txt")
THEME_FILE = os.path.join(HERE, "theme.txt")

# Claude desktop app AppUserModelID (constant for the Windows Store build).
CLAUDE_APP = os.environ.get(
    "CLAUDE_PET_APP_AUMID", r"shell:AppsFolder\Claude_pzs8sxrjxfjjc!Claude")
CLICK_THRESHOLD = 5

# Notification card: shows Claude's latest response; reply box resumes the chat.
MESSAGE_FILE = os.path.join(HERE, "pet_message.json")

# Approval green-dot (Codex parity), QUEUED: each PreToolUse hook (pet_approve.py)
# from ANY session drops its own pet_approvals/<id>.req; the pet shows ONE dot
# (with a count badge if several are pending) and the click writes
# pet_approvals/<id>.resp ("allow"/"deny"). One pet handles the whole fleet.
APPROVAL_DIR = os.path.join(HERE, "pet_approvals")
# A .req older than this was abandoned by a hook that died/timed out (the live
# hook removes its own request well before this) -> the pet cleans it so an
# orphan can't leave a dot stuck on screen forever.
STALE_REQ_SECS = 2100


def _find_claude_exe():
    """Locate claude.exe portably: env override -> latest install -> PATH."""
    env = os.environ.get("CLAUDE_PET_CLAUDE_EXE")
    if env and os.path.exists(env):
        return env
    base = os.path.join(os.environ.get("APPDATA", ""), "Claude", "claude-code")
    if os.path.isdir(base):
        cands = [os.path.join(base, d, "claude.exe") for d in os.listdir(base)]
        cands = [c for c in cands if os.path.exists(c)]
        if cands:
            return max(cands, key=os.path.getmtime)
    from shutil import which
    return which("claude") or "claude"


CLAUDE_EXE = _find_claude_exe()
PROJECT_DIR = os.environ.get("CLAUDE_PET_PROJECT_DIR", os.path.expanduser("~"))
CARD_BG = "#1E1E24"
CARD_FG = "#ECECEC"
CARD_SUB = "#B7B7BE"
CARD_BORDER = "#3A3A42"
CARD_W = 300
COLLAPSE_CHARS = 90
MSG_MAX_LINES = 4          # max visible message lines before it scrolls

C = {
    "O": "#D97757", "L": "#E8997B", "D": "#A8492B",
    "E": "#2B1A12", "W": "#F4E4DC", "RED": "#C0392B", "DOT": "#D97757",
}

BODY = [
    "................",
    "...DDDDDDDDDD...",
    "..DLLLLLLLLLLD..",
    "..DOOOOOOOOOOD..",
    "OODOOOOOOOOOODOO",
    "OODOOOOOOOOOODOO",
    "..DOOOOOOOOOOD..",
    "..DOOOOOOOOOOD..",
    "..DOOOOOOOOOOD..",
    "..DOOOOOOOOOOD..",
    "..DOOOOOOOOOOD..",
    "..DDDDDDDDDDDD..",
]
GRID_W, GRID_H = 16, 12
LEG_COLS = (3, 6, 9, 12)
EYE_L, EYE_R = 5, 9
FOOT_ROW = 14          # sprite row the feet rest on (for ball alignment)

VALID_STATES = (
    "idle", "running-right", "running-left", "waving", "jumping",
    "failed", "waiting", "running", "review", "auto",
)
THEMES = ("none", "soccer")
BALL_CELLS = 6

# Skins: animated GIF mascot packs. Each skin is a folder containing
# gif/<state>.gif (192x208 frames). Point CLAUDE_PET_SKINS_DIR at your packs root.
SKINS_DIR = os.environ.get(
    "CLAUDE_PET_SKINS_DIR", os.path.join(HERE, "skins"))
SKIN_FILE = os.path.join(HERE, "skin.txt")
SKIN_SUBSAMPLE = 2          # 192px sprite -> 96px on screen
STATE_GIF = {
    "idle": "idle", "waiting": "waiting", "running": "running", "review": "review",
    "waving": "waving", "jumping": "jumping", "failed": "failed",
    "running-right": "running-right", "running-left": "running-left",
}


# ---------------------------------------------------------------------------
class Ball:
    """A soccer ball in its own transparent always-on-top window."""

    def __init__(self, root, ground_top):
        self.root = root
        self.w = BALL_CELLS * SCALE
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.config(bg=TRANSPARENT)
        try:
            self.win.attributes("-transparentcolor", TRANSPARENT)
        except tk.TclError:
            pass
        self.canvas = tk.Canvas(self.win, width=self.w, height=self.w,
                                bg=TRANSPARENT, highlightthickness=0, bd=0)
        self.canvas.pack()
        self.ground = ground_top
        self.x = float(root.winfo_screenwidth() // 2)
        self.y = float(ground_top)
        self.vx = 0.0
        self.vy = 0.0
        self._place()
        self.draw()

    def _place(self):
        self.win.geometry(f"{self.w}x{self.w}+{int(self.x)}+{int(self.y)}")

    def kick(self, vx, vy):
        self.vx, self.vy = vx, vy

    def moving(self):
        return abs(self.vx) > 0.6 or abs(self.vy) > 0.6 or self.y < self.ground - 1

    def update(self):
        sw = self.root.winfo_screenwidth()
        self.vy += 1.3                              # gravity
        self.x += self.vx
        self.y += self.vy
        if self.y >= self.ground:                   # hit the floor
            self.y = self.ground
            self.vy = -self.vy * 0.45 if abs(self.vy) > 2 else 0.0
            self.vx *= 0.90                          # rolling friction
        if self.x < 0:
            self.x, self.vx = 0.0, -self.vx * 0.6
        elif self.x > sw - self.w:
            self.x, self.vx = float(sw - self.w), -self.vx * 0.6
        if abs(self.vx) < 0.2:
            self.vx = 0.0
        self._place()
        self.draw()

    def draw(self):
        self.canvas.delete("all")
        r = self.w
        s = SCALE
        cx = cy = r / 2.0
        self.canvas.create_oval(2, 2, r - 2, r - 2, fill="#FFFFFF", outline="#2A2A2A")
        self.canvas.create_polygon(
            cx, cy - 1.7 * s, cx + 1.5 * s, cy - 0.5 * s, cx + 0.95 * s, cy + 1.2 * s,
            cx - 0.95 * s, cy + 1.2 * s, cx - 1.5 * s, cy - 0.5 * s,
            fill="#222222", outline="")
        self.canvas.create_oval(cx + 1.2 * s, cy - 1.9 * s, cx + 2.1 * s, cy - 1.0 * s,
                                fill="#222222", outline="")
        self.canvas.create_oval(cx - 2.1 * s, cy - 1.9 * s, cx - 1.2 * s, cy - 1.0 * s,
                                fill="#222222", outline="")

    def destroy(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass


# ---------------------------------------------------------------------------
class NotificationCard:
    """A toast under the pet: title + Claude's reply, with an inline reply box.

    Clicking the body opens the Claude app. Typing in the reply box resumes the
    same conversation headlessly (claude -p -r <session_id>) and shows the answer.
    """

    def __init__(self, root):
        self.root = root
        self.title = ""
        self.text = ""
        self.session_id = ""
        self.expanded = False
        self.collapsed = False
        self.busy = False
        self.visible = False
        self.session = None          # live PetSession (Door B); lazily started
        self.session_for = None      # which session_id self.session is bound to

        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=CARD_BORDER)
        self.frame = tk.Frame(self.win, bg=CARD_BG, bd=0,
                              highlightbackground=CARD_BORDER, highlightthickness=1)
        self.frame.pack(fill="both", expand=True, padx=1, pady=1)

        top = tk.Frame(self.frame, bg=CARD_BG)
        top.pack(fill="x", padx=10, pady=(8, 0))
        self.close_btn = tk.Label(top, text="✕", bg=CARD_BG, fg=CARD_SUB,
                                  cursor="hand2", font=("Segoe UI", 11))
        self.close_btn.pack(side="left")
        self.close_btn.bind("<Button-1>", lambda e: self.hide())
        self.toggle_btn = tk.Label(top, text="▾", bg=CARD_BG, fg=CARD_SUB,
                                   cursor="hand2", font=("Segoe UI", 11))
        self.toggle_btn.pack(side="right")
        self.toggle_btn.bind("<Button-1>", lambda e: self.toggle_collapse())
        self.status = tk.Label(top, text="", bg=CARD_BG, fg="#2ECC71",
                               font=("Segoe UI", 11, "bold"))
        self.status.pack(side="right", padx=(0, 8))
        self.title_lbl = tk.Label(top, text="", bg=CARD_BG, fg=CARD_FG,
                                  font=("Segoe UI", 10, "bold"), anchor="w",
                                  justify="left", cursor="hand2", wraplength=CARD_W - 96)
        self.title_lbl.pack(side="left", padx=(8, 8))

        self.msg_frame = tk.Frame(self.frame, bg=CARD_BG)
        self.msg_frame.pack(fill="x", padx=12, pady=(2, 6))
        self.msg_scroll = tk.Scrollbar(self.msg_frame, orient="vertical", width=10)
        self.msg_scroll.pack(side="right", fill="y")
        self.msg_text = tk.Text(self.msg_frame, height=MSG_MAX_LINES, width=1,
                                wrap="word", bg=CARD_BG, fg=CARD_SUB, bd=0,
                                highlightthickness=0, padx=0, pady=0,
                                font=("Segoe UI", 9), cursor="arrow",
                                yscrollcommand=self.msg_scroll.set)
        self.msg_text.pack(side="left", fill="both", expand=True)
        self.msg_scroll.config(command=self.msg_text.yview)
        self.msg_text.bind(
            "<MouseWheel>",
            lambda e: (self.msg_text.yview_scroll(int(-e.delta / 120), "units"), "break")[1])
        self.title_lbl.bind("<Button-1>", self.on_body_click)

        self.reply_row = tk.Frame(self.frame, bg=CARD_BG)
        self.reply_row.pack(fill="x", padx=10, pady=(0, 9))
        self.entry = tk.Entry(self.reply_row, bg="#2A2A31", fg=CARD_FG,
                              insertbackground=CARD_FG, relief="flat",
                              font=("Segoe UI", 9))
        self.entry.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 6))
        self.entry.insert(0, "Reply")
        self.entry.bind("<FocusIn>", self._clear_placeholder)
        self.entry.bind("<Return>", lambda e: self.send())
        self.reply_btn = tk.Label(self.reply_row, text="Reply", bg="#34343C", fg=CARD_FG,
                                  cursor="hand2", font=("Segoe UI", 9), padx=12, pady=5)
        self.reply_btn.pack(side="right")
        self.reply_btn.bind("<Button-1>", lambda e: self.send())

        self.win.withdraw()
        self._round_corners()

    # -- helpers ------------------------------------------------------------
    def _round_corners(self):
        """Smooth, rounded corners via the Windows 11 DWM corner preference."""
        try:
            from ctypes import windll, byref, c_int
            self.win.update_idletasks()
            wid = self.win.winfo_id()
            parent = windll.user32.GetParent(wid)
            # DWMWA_WINDOW_CORNER_PREFERENCE = 33, DWMWCP_ROUND = 2
            for h in (parent, wid):
                if h:
                    windll.dwmapi.DwmSetWindowAttribute(h, 33, byref(c_int(2)), 4)
        except Exception:
            pass

    def _clear_placeholder(self, _e):
        if self.entry.get() == "Reply":
            self.entry.delete(0, "end")

    def _set_text(self, txt):
        self.msg_text.config(state="normal")
        self.msg_text.delete("1.0", "end")
        self.msg_text.insert("1.0", (txt or "").strip())
        self.msg_text.update_idletasks()
        try:
            lines = self.msg_text.count("1.0", "end", "displaylines")[0]
        except Exception:
            lines = MSG_MAX_LINES
        self.msg_text.config(height=max(1, min(MSG_MAX_LINES, lines)))
        self.msg_text.config(state="disabled")
        self.msg_text.yview_moveto(0.0)

    def render(self):
        self.title_lbl.config(text=self.title or "Claude")
        self.status.config(text=("⟳" if self.busy else "✓"),
                           fg=("#B7B7BE" if self.busy else "#2ECC71"))
        self.toggle_btn.config(text=("▸" if self.collapsed else "▾"))
        if self.collapsed:
            self.msg_frame.pack_forget()
            self.reply_row.pack_forget()
        else:
            self._set_text(self.text)
            if not self.msg_frame.winfo_ismapped():
                self.msg_frame.pack(fill="x", padx=12, pady=(2, 6))
                self.reply_row.pack(fill="x", padx=10, pady=(0, 9))

    def toggle_collapse(self):
        self.collapsed = not self.collapsed
        self.render()

    def show(self, title, text, session_id):
        # A genuinely new conversation arrived -> retire the old live session so
        # the next reply re-binds to the conversation now on screen.
        if session_id and session_id != self.session_for:
            self._close_session()
        self.title, self.text, self.session_id = title, text, session_id
        self.expanded = False
        self.collapsed = False
        self.busy = False
        self.visible = True
        self.render()
        self.win.deiconify()
        self.win.lift()

    def _close_session(self):
        if self.session is not None:
            try:
                self.session.close()
            except Exception:
                pass
        self.session = None
        self.session_for = None

    def hide(self):
        self.visible = False
        self.win.withdraw()

    def on_body_click(self, _e):
        try:
            subprocess.Popen(["explorer.exe", CLAUDE_APP])
        except Exception:
            pass

    def place_under(self, x, y):
        sw = self.root.winfo_screenwidth()
        cx = min(max(0, x), sw - CARD_W)
        self.win.geometry(f"{CARD_W}x{self.win.winfo_reqheight()}+{int(cx)}+{int(y)}")
        self._apply_region()

    def _apply_region(self):
        """Clip the card to a larger rounded-rect than DWM's default radius."""
        try:
            from ctypes import windll
            h = self.win.winfo_reqheight()
            if h <= 1 or (CARD_W, h) == getattr(self, "_rgn_size", None):
                return
            self._rgn_size = (CARD_W, h)
            wid = self.win.winfo_id()
            hwnd = windll.user32.GetParent(wid) or wid
            r = 22
            rgn = windll.gdi32.CreateRoundRectRgn(0, 0, CARD_W + 1, h + 1, r, r)
            windll.user32.SetWindowRgn(hwnd, rgn, True)
        except Exception:
            pass

    # -- reply --------------------------------------------------------------
    def send(self):
        if self.busy:
            return
        text = self.entry.get().strip()
        if not text or text == "Reply" or not self.session_id:
            return
        self.entry.delete(0, "end")
        self.busy = True
        self.text = "Sending: " + text
        self.render()
        threading.Thread(target=self._run_reply, args=(text, self.session_id),
                         daemon=True).start()

    def _run_reply(self, text, session_id):
        """Live reply over a persistent session (Door B), not a one-shot query.

        The first reply spawns a `claude` streaming child bound to this
        conversation; later replies reuse it, so context is kept live. Falls
        back to a one-shot `claude -p -r` only if the live session won't start.
        """
        try:
            if self.session is None or not self.session.alive:
                self.session = PetSession(CLAUDE_EXE, PROJECT_DIR, resume_id=session_id)
                self.session.start()
                self.session_for = session_id
            resp = self.session.send(text)
            if resp in ("(session not running)", "(session ended)"):
                raise RuntimeError(resp)
        except Exception:
            # Last-ditch fallback: stateless one-shot resume.
            try:
                proc = subprocess.run(
                    [CLAUDE_EXE, "-p", "-r", session_id, text],
                    capture_output=True, text=True, cwd=PROJECT_DIR, timeout=300,
                )
                resp = (proc.stdout or "").strip() or (proc.stderr or "").strip() or "(no response)"
            except Exception as exc:
                resp = "Reply failed: " + str(exc)
        self.root.after(0, lambda: self._reply_done(resp))

    def _reply_done(self, resp):
        self.busy = False
        self.text = resp
        self.expanded = False
        self.render()
        self.win.lift()


# ---------------------------------------------------------------------------
class ApprovalCue:
    """Codex-style approval, QUEUED: one green dot above the pet's head whenever
    one or more agents are waiting on a tool approval (a badge shows the count).
    Click -> Allow/Decline popup for the oldest pending request; decide it and
    the next takes its place. One pet handles the whole multi-agent fleet, so
    you never miss an approval and never get a swarm of pop-ups.
    """

    DOT = 28                       # dot window size (px)

    def __init__(self, root, on_decide):
        self.root = root
        self.on_decide = on_decide       # callback(req_id, "allow"|"deny")
        self.items = []                  # [{id, tool, detail, ts}], oldest first
        self.visible = False
        self.popup = None
        self._shown_id = None            # id currently in the popup

        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.config(bg=TRANSPARENT)
        try:
            self.win.attributes("-transparentcolor", TRANSPARENT)
        except tk.TclError:
            pass
        self.canvas = tk.Canvas(self.win, width=self.DOT, height=self.DOT,
                                bg=TRANSPARENT, highlightthickness=0, bd=0,
                                cursor="hand2")
        self.canvas.pack()
        self.canvas.bind("<Button-1>", lambda e: self.open_popup())
        self.win.withdraw()

    # -- queue --------------------------------------------------------------
    def update(self, items):
        """items: pending request dicts (oldest first), from pet_approvals/*.req."""
        self.items = items
        if items:
            if not self.visible:
                self.visible = True
                self.win.deiconify()
                self.win.lift()
            ids = [i["id"] for i in items]
            if self.popup is not None and self._shown_id not in ids:
                self._refresh_popup()        # the shown one got handled elsewhere
        elif self.visible:
            self.hide()

    def hide(self):
        self.visible = False
        self._close_popup()
        self.win.withdraw()

    def place_above(self, cx, head_y):
        x = int(cx - self.DOT / 2)
        y = int(head_y - self.DOT - 2)
        self.win.geometry(f"{self.DOT}x{self.DOT}+{x}+{y}")

    def draw(self, t):
        """Pulsing green dot; shows a count when several approvals are queued."""
        self.canvas.delete("all")
        c = self.DOT / 2.0
        pulse = (math.sin(t * 0.25) + 1) * 0.5
        outer = 8 + pulse * 4
        self.canvas.create_oval(c - outer, c - outer, c + outer, c + outer,
                                outline="#2ECC71", width=2)
        self.canvas.create_oval(c - 7, c - 7, c + 7, c + 7,
                                fill="#2ECC71", outline="#27AE60")
        n = len(self.items)
        self.canvas.create_text(c, c, text=(str(n) if n > 1 else "!"),
                                fill="#0B3D1E", font=("Segoe UI", 9, "bold"))

    # -- popup --------------------------------------------------------------
    def open_popup(self):
        if not self.items:
            return
        self._refresh_popup()

    def _refresh_popup(self):
        self._close_popup()
        if self.items:
            self._build_popup(self.items[0])

    def _build_popup(self, item):
        self._shown_id = item["id"]
        more = len(self.items) - 1
        p = tk.Toplevel(self.root)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        p.configure(bg=CARD_BORDER)
        frame = tk.Frame(p, bg=CARD_BG, bd=0,
                         highlightbackground=CARD_BORDER, highlightthickness=1)
        frame.pack(fill="both", expand=True, padx=1, pady=1)
        head = "Approval needed" + ((" (+%d more)" % more) if more > 0 else "")
        tk.Label(frame, text=head, bg=CARD_BG, fg="#2ECC71",
                 font=("Segoe UI", 10, "bold"), anchor="w").pack(
                     fill="x", padx=12, pady=(10, 0))
        tk.Label(frame, text=item.get("tool", "Tool"), bg=CARD_BG, fg=CARD_FG,
                 font=("Segoe UI", 10, "bold"), anchor="w").pack(
                     fill="x", padx=12, pady=(4, 0))
        if item.get("detail"):
            tk.Label(frame, text=item["detail"], bg=CARD_BG, fg=CARD_SUB,
                     font=("Consolas", 9), anchor="w", justify="left",
                     wraplength=240).pack(fill="x", padx=12, pady=(2, 6))
        btns = tk.Frame(frame, bg=CARD_BG)
        btns.pack(fill="x", padx=12, pady=(2, 11))
        allow = tk.Label(btns, text="Allow", bg="#2ECC71", fg="#0B3D1E",
                         cursor="hand2", font=("Segoe UI", 9, "bold"),
                         padx=16, pady=5)
        allow.pack(side="left")
        allow.bind("<Button-1>", lambda e: self.decide("allow"))
        decline = tk.Label(btns, text="Decline", bg="#34343C", fg=CARD_FG,
                           cursor="hand2", font=("Segoe UI", 9), padx=14, pady=5)
        decline.pack(side="right")
        decline.bind("<Button-1>", lambda e: self.decide("deny"))
        self.popup = p
        self._place_popup()

    def _place_popup(self):
        if not self.popup:
            return
        self.popup.update_idletasks()
        w = self.popup.winfo_reqwidth()
        h = self.popup.winfo_reqheight()
        sw = self.root.winfo_screenwidth()
        dx = self.win.winfo_x()
        dy = self.win.winfo_y()
        x = min(max(0, dx + self.DOT // 2 - w // 2), sw - w)
        y = max(0, dy - h - 4)
        self.popup.geometry(f"{w}x{h}+{int(x)}+{int(y)}")

    def _close_popup(self):
        if self.popup is not None:
            try:
                self.popup.destroy()
            except tk.TclError:
                pass
            self.popup = None
        self._shown_id = None

    def decide(self, decision):
        rid = self._shown_id
        if rid is not None:
            self.items = [i for i in self.items if i["id"] != rid]
            try:
                self.on_decide(rid, decision)
            except Exception:
                pass
        if self.items:
            self._refresh_popup()
        else:
            self.hide()


# ---------------------------------------------------------------------------
class Skin:
    """An animated GIF mascot pack: gif/<state>.gif (192x208 frames)."""

    def __init__(self, root, path):
        self.root = root
        self.path = path
        self.name = os.path.basename(path.rstrip("\\/"))
        self.gif_dir = os.path.join(path, "gif")
        self._cache = {}                      # gif-name -> [PhotoImage, ...]

    def _load(self, gif_name):
        if gif_name in self._cache:
            return self._cache[gif_name]
        gif = os.path.join(self.gif_dir, gif_name + ".gif")
        frames = []
        if os.path.exists(gif):
            i = 0
            while True:
                try:
                    img = tk.PhotoImage(file=gif, format="gif -index %d" % i)
                except tk.TclError:
                    break
                if SKIN_SUBSAMPLE > 1:
                    img = img.subsample(SKIN_SUBSAMPLE)
                frames.append(img)
                i += 1
        self._cache[gif_name] = frames
        return frames

    def frames(self, state):
        name = STATE_GIF.get(state, "idle")
        f = self._load(name)
        if not f and name != "idle":
            f = self._load("idle")
        return f


# ---------------------------------------------------------------------------
class ClaudePet:
    def __init__(self):
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.config(bg=TRANSPARENT)
        try:
            self.root.attributes("-transparentcolor", TRANSPARENT)
        except tk.TclError:
            pass

        self.skin_px = 192 // SKIN_SUBSAMPLE          # on-screen skin size
        self.top_pad = 8 * SCALE                       # room for status bubble
        cw = max(GRID_W * SCALE, self.skin_px)
        ch = max(GRID_H * SCALE, self.skin_px)
        self.win_w = cw + 6 * SCALE
        self.win_h = self.top_pad + ch + 10 * SCALE
        self.canvas = tk.Canvas(self.root, width=self.win_w, height=self.win_h,
                                bg=TRANSPARENT, highlightthickness=0, bd=0)
        self.canvas.pack()

        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.x = sw - self.win_w - 60
        self.y = sh - self.win_h - 80
        self._place()

        self.t = 0
        self.state = "idle"
        self.forced = None
        self.auto_timer = random.randint(25, 60)
        self.auto_dir = 1
        self.facing = 1
        self.blink_until = 0
        self.next_blink = 20
        self.happy_until = 0
        self.kick_until = 0
        self.kick_cd = 0
        self.dragging = False
        self.drag_dx = self.drag_dy = 0
        self._moved = False
        self._press_xy = (0, 0)
        self.file_poll = 0
        self.file_mtime = None
        self.msg_poll = 0
        try:
            self.msg_mtime = os.path.getmtime(MESSAGE_FILE)
        except OSError:
            self.msg_mtime = None

        self.theme = self.load_theme()
        self.ball = None
        self.card = NotificationCard(self.root)
        self.skin = None
        self.load_skin()

        # Approval green-dot (Codex parity), queued across all sessions.
        self.approval = ApprovalCue(self.root, self.write_approval_response)
        self.approval_poll = 0
        try:
            os.makedirs(APPROVAL_DIR, exist_ok=True)
            for f in os.listdir(APPROVAL_DIR):    # drop stale responses from a past run
                if f.endswith(".resp"):
                    os.remove(os.path.join(APPROVAL_DIR, f))
        except OSError:
            pass

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Double-Button-1>", lambda e: setattr(self, "happy_until", self.t + 9))
        self.canvas.bind("<Button-3>", self.on_menu)
        self.root.bind("<Escape>", lambda e: self.root.destroy())

        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label="Claude Pet", state="disabled")
        self.menu.add_separator()
        theme_menu = tk.Menu(self.menu, tearoff=0)
        theme_menu.add_command(label="Soccer  (FIFA) ⚽", command=lambda: self.set_theme("soccer"))
        theme_menu.add_command(label="None (turn theme off)", command=lambda: self.set_theme("none"))
        self.menu.add_cascade(label="Theme", menu=theme_menu)
        skin_menu = tk.Menu(self.menu, tearoff=0)
        skin_menu.add_command(label="None (built-in coral)", command=lambda: self.set_skin("none"))
        for sk in self.discover_skins():
            skin_menu.add_command(label=sk, command=lambda v=sk: self.set_skin(v))
        self.menu.add_cascade(label="Skin", menu=skin_menu)
        preview = tk.Menu(self.menu, tearoff=0)
        for s in ("idle", "waiting", "running", "review", "waving",
                  "jumping", "running-right", "running-left", "failed"):
            preview.add_command(label=s, command=lambda v=s: self.set_state(v))
        self.menu.add_cascade(label="Preview state", menu=preview)
        self.menu.add_command(label="Follow Claude (auto)", command=lambda: self.set_state("auto"))
        self.menu.add_separator()
        self.menu.add_command(label="Show last message", command=self.show_last_message)
        self.menu.add_command(label="Center on screen", command=self.center)
        self.menu.add_command(label="Quit", command=self.root.destroy)

        if self.theme == "soccer":
            self.ball = Ball(self.root, self.foot_line() - BALL_CELLS * SCALE)

        self.draw()
        self.loop()

    # -- window helpers -----------------------------------------------------
    def _place(self):
        self.root.geometry(f"{self.win_w}x{self.win_h}+{int(self.x)}+{int(self.y)}")

    def foot_line(self):
        sprite_h = self.skin_px if self.skin is not None else FOOT_ROW * SCALE
        return self.y + self.top_pad + sprite_h

    # -- skins --------------------------------------------------------------
    def discover_skins(self):
        found = []
        try:
            for d in sorted(os.listdir(SKINS_DIR)):
                if os.path.isdir(os.path.join(SKINS_DIR, d, "gif")):
                    found.append(d)
        except OSError:
            pass
        return found

    def set_skin(self, name):
        if name == "none":
            self.skin = None
        else:
            path = os.path.join(SKINS_DIR, name)
            if not os.path.isdir(os.path.join(path, "gif")):
                return
            self.skin = Skin(self.root, path)
        try:
            with open(SKIN_FILE, "w", encoding="utf-8") as fh:
                fh.write(name)
        except OSError:
            pass

    def load_skin(self):
        try:
            with open(SKIN_FILE, "r", encoding="utf-8") as fh:
                name = fh.read().strip()
        except OSError:
            return
        if name and name != "none":
            path = os.path.join(SKINS_DIR, name)
            if os.path.isdir(os.path.join(path, "gif")):
                self.skin = Skin(self.root, path)

    def center(self):
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.x, self.y = (sw - self.win_w) // 2, (sh - self.win_h) // 2
        self._place()

    def show_last_message(self):
        try:
            with open(MESSAGE_FILE, "r", encoding="utf-8") as fh:
                m = json.load(fh)
            self.card.show(m.get("title", "Claude"), m.get("text", ""),
                           m.get("session_id", ""))
        except (OSError, ValueError):
            pass

    def set_state(self, s):
        self.forced = None if s == "auto" else (s if s in VALID_STATES else self.forced)

    # -- theme --------------------------------------------------------------
    def load_theme(self):
        try:
            with open(THEME_FILE, "r", encoding="utf-8") as fh:
                v = fh.read().strip().lower()
            if v in THEMES:
                return v
        except OSError:
            pass
        self.save_theme("soccer")     # default ON for FIFA season
        return "soccer"

    def save_theme(self, name):
        try:
            with open(THEME_FILE, "w", encoding="utf-8") as fh:
                fh.write(name)
        except OSError:
            pass

    def set_theme(self, name):
        if name not in THEMES:
            return
        self.theme = name
        self.save_theme(name)
        if name == "soccer":
            if not self.ball:
                self.ball = Ball(self.root, self.foot_line() - BALL_CELLS * SCALE)
        else:
            if self.ball:
                self.ball.destroy()
                self.ball = None

    # -- pixel drawing ------------------------------------------------------
    def px(self, ox, oy, c, r, color, w=1, h=1):
        x0, y0 = ox + c * SCALE, oy + r * SCALE
        self.canvas.create_rectangle(x0, y0, x0 + w * SCALE, y0 + h * SCALE,
                                     fill=color, outline=color)

    def draw_body(self, ox, oy):
        for r, line in enumerate(BODY):
            for c, ch in enumerate(line):
                col = C.get(ch)
                if col:
                    self.px(ox, oy, c, r, col)

    def draw_legs(self, ox, oy, offsets, drop=0):
        for i, base in enumerate(LEG_COLS):
            c = base + offsets[i]
            self.px(ox, oy, c, 12 + drop, C["O"])
            self.px(ox, oy, c, 13 + drop, C["D"])

    def draw_kick_leg(self, ox, oy, facing):
        # one leg thrusts toward the ball
        if facing > 0:
            self.px(ox, oy, 13, 12, C["O"]); self.px(ox, oy, 14, 12, C["O"])
            self.px(ox, oy, 15, 13, C["D"])
        else:
            self.px(ox, oy, 2, 12, C["O"]); self.px(ox, oy, 1, 12, C["O"])
            self.px(ox, oy, 0, 13, C["D"])

    def draw_eye(self, ox, oy, ex, dx, dy, blink, sad):
        c, r = ex + dx, 4 + dy
        if blink:
            self.px(ox, oy, c, 5, C["D"], w=2); return
        if sad:
            self.px(ox, oy, c, 5, C["E"], w=2); return
        self.px(ox, oy, c, r, C["E"], w=2, h=2)
        self.px(ox, oy, c + 1, r, C["W"])

    def draw_arm_up(self, ox, oy, lift):
        self.px(ox, oy, 14, 4 - lift, C["O"])
        self.px(ox, oy, 14, 5 - lift, C["O"])
        self.px(ox, oy, 15, 3 - lift, C["O"])

    def bubble(self, ox, oy, text, color):
        cx = ox + (GRID_W // 2) * SCALE
        self.canvas.create_text(cx, oy - 3 * SCALE, text=text, fill=color,
                                font=("Segoe UI", max(9, SCALE * 3), "bold"))

    # -- per-state frame ----------------------------------------------------
    def frame(self):
        t = self.t
        f = {"bob": 0, "legs": (0, 0, 0, 0), "drop": 0, "dx": 0, "dy": 0,
             "blink": t < self.blink_until, "sad": False, "arm": None,
             "bubble": None, "shake": 0, "move": 0, "kick": 0}
        s = self.state
        if s == "idle":
            f["bob"] = int((math.sin(t * 0.18) + 1) * 1.0)
        elif s == "waiting":
            f["bob"] = int((math.sin(t * 0.10) + 1) * 0.8)
            f["dx"] = (-1, 0, 1, 0)[(t // 6) % 4]
            if (t // 10) % 3 == 0:
                f["bubble"] = ("...", C["L"])
        elif s == "running":
            f["bob"] = int((math.sin(t * 0.5) + 1) * 1.0)
            f["legs"] = (0, 1, 0, 1) if (t // 2) % 2 else (1, 0, 1, 0)
            f["dy"] = 1
            f["bubble"] = (("·", "··", "···")[(t // 3) % 3], C["DOT"])
        elif s == "review":
            f["bob"] = int((math.sin(t * 0.12) + 1) * 0.8)
            f["dx"] = (-1, -1, 1, 1)[(t // 6) % 4]
            f["dy"] = 1
            f["bubble"] = ("?", C["O"])
        elif s == "waving":
            f["arm"] = (0, 1, 2, 1)[(t // 3) % 4]
        elif s == "jumping":
            arc = (0, -3, -5, -3, 0)[(t // 2) % 5]
            f["bob"] = arc
            if arc <= -4:
                f["legs"] = (1, 1, -1, -1)
        elif s == "running-right":
            f["move"] = 3
            f["legs"] = (0, 1, 0, 1) if (t // 2) % 2 else (1, 0, 1, 0)
            f["dx"] = 1
            f["bob"] = int(abs(math.sin(t * 0.6)) * 2)
        elif s == "running-left":
            f["move"] = -3
            f["legs"] = (1, 0, 1, 0) if (t // 2) % 2 else (0, 1, 0, 1)
            f["dx"] = -1
            f["bob"] = int(abs(math.sin(t * 0.6)) * 2)
        elif s == "failed":
            f["drop"] = 1; f["bob"] = 2; f["sad"] = True
            f["shake"] = (1, -1)[(t // 2) % 2] if t % 8 < 4 else 0
            f["bubble"] = ("✕", C["RED"])

        if self.t < self.kick_until:
            f["kick"] = self.facing
            f["dx"] = self.facing
        if self.t < self.happy_until:
            f["bob"] = -3
            f["bubble"] = ("♡", C["O"])
        return f

    # -- main loop ----------------------------------------------------------
    def loop(self):
        self.t += 1
        self.poll_state_file()
        self.poll_message_file()
        self.poll_approvals()
        if self.kick_cd > 0:
            self.kick_cd -= 1

        if not self.dragging:
            if self.t >= self.next_blink and self.blink_until < self.t:
                self.blink_until = self.t + 2
                self.next_blink = self.t + random.randint(15, 55)

            if self.forced:
                self.state = self.forced
            elif self.theme == "soccer" and self.ball is not None:
                self.soccer_ai()
            else:
                self.autonomous()

            fr = self.frame()
            if fr["move"]:
                self.x += fr["move"]
                sw = self.root.winfo_screenwidth()
                if self.x < 0:
                    self.x = 0
                    self.auto_dir = 1
                elif self.x > sw - self.win_w:
                    self.x = sw - self.win_w
                    self.auto_dir = -1
                self._place()

        if self.theme == "soccer" and self.ball is not None:
            self.ball.ground = self.foot_line() - self.ball.w
            self.ball.update()

        if self.card.visible:
            self.position_card()

        if self.approval.visible:
            self.approval.place_above(self.x + self.win_w / 2.0,
                                      self.y + self.top_pad)
            self.approval.draw(self.t)
            if self.approval.popup is not None:
                self.approval._place_popup()

        self.draw()
        self.root.after(110, self.loop)

    def position_card(self):
        ch = self.card.win.winfo_reqheight()
        sh = self.root.winfo_screenheight()
        cx = self.x + self.win_w // 2 - CARD_W + 40
        cy = self.y + self.win_h - 6
        if cy + ch > sh - 40:                 # not enough room below -> go above
            cy = self.y - ch + 10
        self.card.place_under(cx, cy)

    def poll_approvals(self):
        self.approval_poll += 1
        if self.approval_poll < 4:           # ~every 0.4s, snappier than the card
            return
        self.approval_poll = 0
        items = []
        try:
            names = os.listdir(APPROVAL_DIR)
        except OSError:
            names = []
        now = time.time()
        live = set()
        for n in names:
            if not n.endswith(".req"):
                continue
            path = os.path.join(APPROVAL_DIR, n)
            try:
                if now - os.path.getmtime(path) > STALE_REQ_SECS:
                    os.remove(path)               # abandoned by a dead hook
                    continue
                with open(path, "r", encoding="utf-8") as fh:
                    items.append(json.load(fh))
                live.add(n[:-4])
            except (OSError, ValueError):
                pass
        for n in names:                           # sweep orphan responses
            if n.endswith(".resp") and n[:-5] not in live:
                try:
                    os.remove(os.path.join(APPROVAL_DIR, n))
                except OSError:
                    pass
        items.sort(key=lambda d: d.get("ts", 0))
        self.approval.update(items)

    def write_approval_response(self, req_id, decision):
        try:
            with open(os.path.join(APPROVAL_DIR, req_id + ".resp"), "w",
                      encoding="utf-8") as fh:
                fh.write(decision)
        except OSError:
            pass
        # Remove the request ourselves so the dot clears immediately even if the
        # originating hook process already died (orphan) and won't clean up.
        try:
            os.remove(os.path.join(APPROVAL_DIR, req_id + ".req"))
        except OSError:
            pass

    def poll_message_file(self):
        self.msg_poll += 1
        if self.msg_poll < 9:
            return
        self.msg_poll = 0
        try:
            mtime = os.path.getmtime(MESSAGE_FILE)
            if mtime == self.msg_mtime:
                return
            self.msg_mtime = mtime
            with open(MESSAGE_FILE, "r", encoding="utf-8") as fh:
                m = json.load(fh)
            if self.card.busy:          # don't clobber a reply in progress
                return
            self.card.show(m.get("title", "Claude"), m.get("text", ""),
                           m.get("session_id", ""))
        except (OSError, ValueError):
            pass

    def autonomous(self):
        self.auto_timer -= 1
        if self.auto_timer <= 0:
            roll = random.random()
            if roll < 0.45:
                self.state, self.auto_timer = "idle", random.randint(25, 55)
            elif roll < 0.65:
                self.state, self.auto_timer = "waiting", random.randint(20, 45)
            elif roll < 0.80:
                self.state, self.auto_timer = "waving", 12
            else:
                self.auto_dir = random.choice((-1, 1))
                self.state = "running-right" if self.auto_dir > 0 else "running-left"
                self.auto_timer = random.randint(12, 30)
        if self.state in ("running-right", "running-left"):
            self.state = "running-right" if self.auto_dir > 0 else "running-left"

    def soccer_ai(self):
        pet_cx = self.x + self.win_w / 2.0
        ball_cx = self.ball.x + self.ball.w / 2.0
        dx = ball_cx - pet_cx
        if self.ball.moving():
            self.state = "idle"            # watch it roll
            return
        if dx > 26:
            self.auto_dir = 1; self.facing = 1
            self.state = "running-right"
        elif dx < -26:
            self.auto_dir = -1; self.facing = -1
            self.state = "running-left"
        else:
            if self.kick_cd <= 0:
                self.do_kick(1 if dx >= 0 else -1)
            else:
                self.state = "idle"

    def do_kick(self, direction):
        self.facing = direction
        self.kick_until = self.t + 5
        self.kick_cd = 24
        self.state = "idle"
        self.ball.kick(direction * (12 + random.randint(0, 5)), -9)

    def poll_state_file(self):
        self.file_poll += 1
        if self.file_poll < 9:
            return
        self.file_poll = 0
        try:
            mtime = os.path.getmtime(STATE_FILE)
            if mtime == self.file_mtime:
                return
            self.file_mtime = mtime
            with open(STATE_FILE, "r", encoding="utf-8") as fh:
                val = fh.read().strip().lower()
            if val in VALID_STATES:
                self.set_state(val)
            elif val in ("", "auto"):
                self.forced = None
        except OSError:
            pass

    # -- render -------------------------------------------------------------
    def draw_skin(self, fr):
        frames = self.skin.frames(self.state)
        if not frames:
            self.skin = None          # bad/empty skin -> fall back to built-in
            return False
        img = frames[(self.t // 3) % len(frames)]
        self._skin_ref = img          # keep a reference so it isn't GC'd
        cx = self.win_w // 2 + fr["shake"] * SCALE
        cy = self.top_pad + img.height() // 2 + fr["bob"] * SCALE
        self.canvas.create_image(cx, cy, image=img)
        if fr["bubble"]:
            self.canvas.create_text(cx, self.top_pad - SCALE, text=fr["bubble"][0],
                                    fill=fr["bubble"][1],
                                    font=("Segoe UI", max(9, SCALE * 3), "bold"))
        return True

    def draw(self):
        self.canvas.delete("all")
        fr = self.frame()
        if self.skin is not None and self.draw_skin(fr):
            return
        ox = (self.win_w - GRID_W * SCALE) // 2 + fr["shake"] * SCALE
        oy = self.top_pad + fr["bob"] * SCALE
        self.draw_legs(ox, oy, fr["legs"], drop=fr["drop"])
        if fr["kick"]:
            self.draw_kick_leg(ox, oy, fr["kick"])
        self.draw_body(ox, oy)
        if fr["arm"] is not None:
            self.draw_arm_up(ox, oy, fr["arm"])
        self.draw_eye(ox, oy, EYE_L, fr["dx"], fr["dy"], fr["blink"], fr["sad"])
        self.draw_eye(ox, oy, EYE_R, fr["dx"], fr["dy"], fr["blink"], fr["sad"])
        if fr["bubble"]:
            self.bubble(ox, oy, fr["bubble"][0], fr["bubble"][1])

    # -- interactions -------------------------------------------------------
    def on_press(self, e):
        self.dragging = True
        self.drag_dx, self.drag_dy = e.x, e.y
        self._press_xy = (self.root.winfo_pointerx(), self.root.winfo_pointery())
        self._moved = False

    def on_drag(self, e):
        if self.dragging:
            px, py = self.root.winfo_pointerx(), self.root.winfo_pointery()
            if (abs(px - self._press_xy[0]) > CLICK_THRESHOLD or
                    abs(py - self._press_xy[1]) > CLICK_THRESHOLD):
                self._moved = True
            self.x = px - self.drag_dx
            self.y = py - self.drag_dy
            self._place()

    def on_release(self, e):
        self.dragging = False
        if not self._moved:
            self.open_claude()

    def open_claude(self):
        try:
            subprocess.Popen(["explorer.exe", CLAUDE_APP])
        except Exception:
            pass

    def on_menu(self, e):
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    ClaudePet().run()
