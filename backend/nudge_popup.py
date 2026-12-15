# -*- coding: utf-8 -*-
"""
nudge_popup.py - the "Gentle Nudge" desktop popup (Tkinter).

Runs as its own small process so a Tk window never fights with the Flask server
threads. monitor_service/popup_manager launch it like this:

    python nudge_popup.py --severity low --message "..." --window "YouTube" --timeout 20

and read ONE line of JSON from stdout when it closes:

    {"action": "ack"}              user clicked "Back to work"
    {"action": "snooze"}           user clicked "Snooze N min"
    {"action": "not_distraction"}  user clicked "Not a distraction"
    {"action": "timeout"}          nobody clicked; it closed itself

Design goals (project objective: *non-intrusive* alerts)
  - Appears in the bottom-right corner, never steals keyboard focus.
  - Stays on top, fades in gently, plays one soft system sound.
  - Closes by itself after --timeout seconds (the timer pauses while the mouse is over it).
"""

import argparse
import json
import sys

SEVERITY_STYLE = {
    "low":    {"accent": "#F5C518", "title": "Gentle nudge"},
    "medium": {"accent": "#FF9F43", "title": "Time to refocus"},
    "high":   {"accent": "#FF6B6B", "title": "Let's get back on track"},
}
BG, BORDER, TEXT, DIM, FAINT = "#1d1f27", "#2b2e38", "#EDEDEF", "#9a9ca6", "#6b6e79"


def _truncate(text, n):
    text = (text or "").strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--severity", default="low", choices=list(SEVERITY_STYLE))
    ap.add_argument("--message", default="You're drifting off-track.")
    ap.add_argument("--window", default="")
    ap.add_argument("--timeout", type=float, default=20)
    ap.add_argument("--snooze-minutes", type=int, default=5)
    ap.add_argument("--sound", type=int, default=1)
    ap.add_argument("--no-feedback", action="store_true", help="hide 'Not a distraction' (used for test popups)")
    args = ap.parse_args(argv)

    try:
        import tkinter as tk
    except Exception as exc:  # tkinter not installed
        print(json.dumps({"action": "unavailable", "error": f"tkinter missing: {exc}"}))
        return 3

    # Crisp text on high-DPI Windows screens.
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

    style = SEVERITY_STYLE[args.severity]
    result = {"action": "timeout"}

    try:
        root = tk.Tk()
    except Exception as exc:  # no display available
        print(json.dumps({"action": "unavailable", "error": f"no display: {exc}"}))
        return 3

    root.overrideredirect(True)             # no title bar / taskbar button -> not intrusive
    root.attributes("-topmost", True)
    root.configure(bg=BORDER)

    W, H = 420, 178
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"{W}x{H}+{sw - W - 24}+{sh - H - 72}")

    card = tk.Frame(root, bg=BG)
    card.pack(fill="both", expand=True, padx=1, pady=1)

    tk.Frame(card, bg=style["accent"], width=5).pack(side="left", fill="y")   # severity strip
    body = tk.Frame(card, bg=BG)
    body.pack(side="left", fill="both", expand=True, padx=16, pady=(12, 0))

    head = tk.Frame(body, bg=BG)
    head.pack(fill="x")
    tk.Label(head, text=style["title"], bg=BG, fg=style["accent"],
             font=("Segoe UI", 11, "bold")).pack(side="left")
    tk.Label(head, text="FocusAgent", bg=BG, fg=FAINT, font=("Segoe UI", 9)).pack(side="right")

    tk.Label(body, text=args.message, bg=BG, fg=TEXT, font=("Segoe UI", 11), justify="left",
             anchor="w", wraplength=W - 60).pack(fill="x", pady=(6, 0))
    if args.window:
        tk.Label(body, text="Now on: " + _truncate(args.window, 44), bg=BG, fg=DIM,
                 font=("Segoe UI", 9), anchor="w").pack(fill="x", pady=(3, 0))

    # ---- buttons --------------------------------------------------------------
    btn_row = tk.Frame(body, bg=BG)
    btn_row.pack(fill="x", pady=(10, 0))

    def finish(action):
        result["action"] = action
        root.destroy()

    def make_button(parent, text, action, primary=False, link=False):
        if primary:
            lbl = tk.Label(parent, text=text, bg=style["accent"], fg="#16171c", cursor="hand2",
                           font=("Segoe UI", 10, "bold"), padx=14, pady=5)
        elif link:
            lbl = tk.Label(parent, text=text, bg=BG, fg=DIM, cursor="hand2",
                           font=("Segoe UI", 9, "underline"), padx=6, pady=5)
        else:
            lbl = tk.Label(parent, text=text, bg="#2b2e38", fg=TEXT, cursor="hand2",
                           font=("Segoe UI", 10), padx=12, pady=5)
        lbl.bind("<Button-1>", lambda _e: finish(action))
        return lbl

    make_button(btn_row, "Back to work", "ack", primary=True).pack(side="left")
    make_button(btn_row, f"Snooze {args.snooze_minutes} min", "snooze").pack(side="left", padx=(8, 0))
    if not args.no_feedback:
        make_button(btn_row, "Not a distraction", "not_distraction", link=True).pack(side="right")

    # ---- countdown bar (pauses while the mouse is over the popup) ---------
    bar = tk.Canvas(root, height=3, bg=BG, highlightthickness=0)
    bar.pack(side="bottom", fill="x", padx=1, pady=(0, 1))
    state = {"left": args.timeout, "hover": False}
    TICK = 0.1

    def tick():
        if not state["hover"]:
            state["left"] -= TICK
        frac = max(0.0, state["left"] / args.timeout) if args.timeout > 0 else 0
        bar.delete("all")
        bar.create_rectangle(0, 0, int((W - 2) * frac), 3, fill=style["accent"], width=0)
        if state["left"] <= 0:
            finish("timeout")
        else:
            root.after(int(TICK * 1000), tick)

    root.bind("<Enter>", lambda _e: state.update(hover=True))
    root.bind("<Leave>", lambda _e: state.update(hover=False))

    # ---- gentle fade-in + one soft sound ---------------------------------------
    def fade(alpha=0.0):
        try:
            root.attributes("-alpha", alpha)
        except Exception:
            return
        if alpha < 0.97:
            root.after(25, lambda: fade(alpha + 0.12))

    fade(0.0)
    if args.sound and sys.platform == "win32":
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass
    elif args.sound:
        try:
            root.bell()
        except Exception:
            pass

    root.after(100, tick)
    root.mainloop()
    print(json.dumps(result))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
