"""The app window. Uses Tkinter, which ships with Python on Mac, Windows and Linux.

Layout: a header drawn in code (gradient + sound wave, no image files), a
sidebar with four pages (Check, Write notes, Library, Settings) and a status
line. Light and dark themes. Buttons are drawn the same way on every system.

Slow work (listening, indexing, downloading) runs in a background thread so
the window stays responsive. Background work must hand window updates to
`self.ui(...)`, because Tk crashes if another thread touches the window.
"""

import math
import os
import queue
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox
from tkinter import font as tkfont

from . import __version__
from .library import data_dir

def clean_geometry(text, screen_w, screen_h, min_w=1040, min_h=740):
    """A window size and place remembered from last time ("1200x800+40+30"), made safe: never smaller than the smallest window, never bigger than
    the screen, and moved back on screen if it was left on a screen that is gone. None when the text is not a size and place."""
    import re
    m = re.fullmatch(r"(\d{3,5})x(\d{3,5})([+-]\d{1,5})([+-]\d{1,5})", str(text or "").strip())
    if not m:
        return None
    w = max(min_w, min(int(m.group(1)), screen_w))
    h = max(min_h, min(int(m.group(2)), screen_h))
    x = max(0, min(int(m.group(3)), screen_w - w))
    y = max(0, min(int(m.group(4)), screen_h - h))
    return f"{w}x{h}+{x}+{y}"


DENSITIES = {"snug": ((12, 3), 8), "normal": ((16, 8), 14), "roomy": ((16, 14), 22)}      # (card padding across and down, space between cards)
TEXT_SIZES = {"normal": 1.0, "large": 1.12, "xlarge": 1.25}                  # how much bigger the writing gets (Settings > Comfort)
FONT_SIZES = dict(f_title=21, f_h2=16, f_body=12, f_small=11, f_caption=10, f_button=12, f_lcd=15, f_mono=13)

THEMES = {
    "dark": dict(bg="#07080b", card="#0f1116", card2="#171a22", text="#e8ebf2", muted="#7b8396",
                 accent="#2ee6a8", accent2="#5b8cff", line="#222632", entry="#0a0b0f", rail="#0b0c10",
                 good="#3ecf8e", warn="#f5b74e", bad="#ff5d6c", key_white="#eceef3", key_black="#15171e"),
    "studio": dict(bg="#1a1c21", card="#23262d", card2="#2d313a", text="#e9ecf1", muted="#8d95a5",     # a mid-dark graphite, like a hardware desk
                   accent="#2ee6a8", accent2="#5b8cff", line="#383c48", entry="#16181c", rail="#1f2126",
                   good="#3ecf8e", warn="#f5b74e", bad="#ff5d6c", key_white="#eceef3", key_black="#15171e"),
    "midnight": dict(bg="#060a14", card="#0c1322", card2="#141d33", text="#e6ecfa", muted="#7c89aa",    # deep navy, like a night-time control room
                     accent="#2ee6a8", accent2="#5b8cff", line="#1d2842", entry="#070c18", rail="#091020",
                     good="#3ecf8e", warn="#f5b74e", bad="#ff5d6c", key_white="#eceef3", key_black="#12151f"),
    "forest": dict(bg="#0a120f", card="#101c17", card2="#18291f", text="#e4f2ea", muted="#7fa08f",       # deep green, like a quiet wood at night
                   accent="#2ee6a8", accent2="#5b8cff", line="#223a2e", entry="#0b1510", rail="#0d1713",
                   good="#3ecf8e", warn="#f5b74e", bad="#ff5d6c", key_white="#eceef3", key_black="#101a14"),
    "dusk": dict(bg="#140d14", card="#1f1520", card2="#2c1d2d", text="#f3e8f1", muted="#a98ca6",         # warm plum, like the sky just after sunset
                 accent="#ff8a5c", accent2="#ffc24a", line="#3d2a3e", entry="#150e16", rail="#1a111b",
                 good="#3ecf8e", warn="#f5b74e", bad="#ff5d6c", key_white="#f1ecef", key_black="#1c121d"),
    "sand": dict(bg="#ece4d6", card="#f8f2e8", card2="#efe6d6", text="#2a2118", muted="#7a6a58",         # warm paper, like a notebook in daylight
                 accent="#d9642b", accent2="#2f7f86", line="#ddd0bb", entry="#f3ecdf", rail="#f1e9db",
                 good="#2f8f5b", warn="#b97800", bad="#cf3a3a", key_white="#fffdf8", key_black="#2b2118"),
    "ocean": dict(bg="#07121c", card="#0d1d2b", card2="#14293b", text="#e3f1fa", muted="#7d9db3",       # deep blue-green, like the sea at dusk
                  accent="#33c8ff", accent2="#7ee8c0", line="#1d3a50", entry="#08151f", rail="#0a1824",
                  good="#3ecf8e", warn="#f5b74e", bad="#ff5d6c", key_white="#e9f0f6", key_black="#0e1a26"),
    "rose": dict(bg="#190e14", card="#25151e", card2="#341e2b", text="#f8e9ef", muted="#b393a2",         # deep wine and rose, like a stage curtain
                 accent="#ff6b9d", accent2="#ffb86b", line="#472a39", entry="#1a0f15", rail="#1f121a",
                 good="#3ecf8e", warn="#f5b74e", bad="#ff5d6c", key_white="#f4eaee", key_black="#20121a"),
    "contrast": dict(bg="#000000", card="#0a0a0a", card2="#181818", text="#ffffff", muted="#cfcfcf",       # black and white with strong edges, easy to read for everyone
                     accent="#ffd400", accent2="#4dd2ff", line="#6a6a6a", entry="#000000", rail="#050505",
                     good="#3dff8b", warn="#ffd400", bad="#ff7a7a", key_white="#ffffff", key_black="#000000"),
    "mint": dict(bg="#e3efe9", card="#f5fbf8", card2="#e8f3ee", text="#12261f", muted="#5d7a6e",         # fresh pale green, a calm daylight look
                 accent="#0e9f77", accent2="#2f6fdd", line="#cfe2d9", entry="#edf6f1", rail="#eaf4ef",
                 good="#1f9d63", warn="#b97800", bad="#d3384a", key_white="#ffffff", key_black="#1c2a25"),
    "sky": dict(bg="#e2edf7", card="#f4f9fe", card2="#e7f0f9", text="#10253a", muted="#5a7389",          # clear pale blue, like a morning sky
                accent="#2a86e0", accent2="#00a6a6", line="#cadbea", entry="#ecf4fb", rail="#e9f1f9",
                good="#1f9d63", warn="#b97800", bad="#d3384a", key_white="#ffffff", key_black="#1b2733"),
    "peach": dict(bg="#f5e8df", card="#fff7f1", card2="#f7ebe2", text="#33211a", muted="#86695b",        # a soft warm cream-and-peach daylight look
                  accent="#e0643a", accent2="#c2417a", line="#ead5c7", entry="#faefe7", rail="#f8ece3",
                  good="#2a9d62", warn="#b97800", bad="#d3384a", key_white="#ffffff", key_black="#2b1f1a"),
    "lavender": dict(bg="#ece6f5", card="#f8f5fd", card2="#efeaf8", text="#211a33", muted="#6e6486",     # a soft lilac daylight look
                     accent="#7a4fd8", accent2="#d0489a", line="#dcd2ee", entry="#f2eefa", rail="#f0ebf9",
                     good="#2a9d62", warn="#b97800", bad="#d3384a", key_white="#ffffff", key_black="#241c36"),
    "copper": dict(bg="#17110e", card="#211915", card2="#2c221c", text="#f1e6df", muted="#a08b7d",         # a dark warm brown with copper highlights
                   accent="#e8935a", accent2="#d9658a", line="#3a2c24", entry="#130e0b", rail="#1a130f",
                   good="#4cc38a", warn="#f5b74e", bad="#ff6a6a", key_white="#f1e6df", key_black="#1a130f"),
    "slate": dict(bg="#10151c", card="#192029", card2="#222b36", text="#e6ecf3", muted="#8794a6",          # a cool dark blue-grey, calmer than Dark
                  accent="#4fb3d9", accent2="#8d7bff", line="#2a3441", entry="#0d1218", rail="#131921",
                  good="#3ecf8e", warn="#f5b74e", bad="#ff5d6c", key_white="#e6ecf3", key_black="#131921"),
    "sage": dict(bg="#e5ebe2", card="#f6f9f4", card2="#ebf0e8", text="#1c2619", muted="#667460",          # a soft grey-green, like dried sage
                 accent="#5b8a4a", accent2="#b0803a", line="#d3dccf", entry="#eff4ec", rail="#ecf1e9",
                 good="#2a9d62", warn="#b97800", bad="#d3384a", key_white="#ffffff", key_black="#1f2a1c"),
    "plum": dict(bg="#150f1a", card="#1f1726", card2="#2a2033", text="#efe6f5", muted="#9d8cab",           # a deep dark purple with soft pink highlights
                 accent="#e56bb4", accent2="#8f7bff", line="#352842", entry="#110b16", rail="#180f1e",
                 good="#4cc38a", warn="#f5b74e", bad="#ff6a7a", key_white="#efe6f5", key_black="#180f1e"),
    "ember": dict(bg="#1a1210", card="#251a16", card2="#32231d", text="#f3e7df", muted="#a8917f",           # a warm dark brown with glowing amber highlights
                  accent="#ff9d3c", accent2="#ff6a4d", line="#43302a", entry="#150e0c", rail="#1d1411",
                  good="#7ccf6a", warn="#ffd25a", bad="#ff6a6a", key_white="#f3e7df", key_black="#1d1411"),
    "iris": dict(bg="#101322", card="#181c30", card2="#222742", text="#e8ebfa", muted="#929ab8",           # a deep indigo with bright blue-violet highlights
                 accent="#7c8cff", accent2="#4fd1ff", line="#2d3355", entry="#0c0f1c", rail="#13172a",
                 good="#4cd6a0", warn="#f5c05a", bad="#ff6f86", key_white="#e8ebfa", key_black="#13172a"),
    "linen": dict(bg="#efe9df", card="#faf6ef", card2="#f1eadf", text="#2a2118", muted="#78695a",           # warm off-white paper with a brown-red accent
                  accent="#b4543a", accent2="#3f7f8c", line="#ddd2c1", entry="#f6f1e8", rail="#f2ece1",
                  good="#2f8f5b", warn="#b97800", bad="#cc3a4a", key_white="#ffffff", key_black="#2a2118"),
    "tide": dict(bg="#0e1a1c", card="#152528", card2="#1d3236", text="#e3f2f1", muted="#86a5a4",           # a deep sea-green with bright aqua highlights
                 accent="#35d6c2", accent2="#7ab8ff", line="#274044", entry="#0a1416", rail="#112023",
                 good="#58d68d", warn="#f2c14e", bad="#ff7070", key_white="#e3f2f1", key_black="#112023"),
    "dawn": dict(bg="#f3ebe6", card="#fcf7f4", card2="#f5ece7", text="#2c2024", muted="#826b70",           # a soft pink-peach morning light with a rose-gold accent
                 accent="#c75a72", accent2="#d08a3c", line="#e4d3cc", entry="#f8f0eb", rail="#f6ede8",
                 good="#2f9460", warn="#b97800", bad="#cb3350", key_white="#ffffff", key_black="#2c2024"),
    "storm": dict(bg="#13161d", card="#1b2029", card2="#252b37", text="#e6e9f0", muted="#8d95a6",           # a cool slate-grey night with steel-blue and lightning-yellow highlights
                  accent="#6fa8ff", accent2="#f4c542", line="#303847", entry="#0f1218", rail="#161a22",
                  good="#4fd18b", warn="#f4c542", bad="#ff6b6b", key_white="#e6e9f0", key_black="#161a22"),
    "cedar": dict(bg="#171310", card="#211b16", card2="#2d251e", text="#efe5da", muted="#a3917e",           # a dark reddish wood with warm gold highlights
                  accent="#e0a458", accent2="#c9573b", line="#3d3228", entry="#120e0b", rail="#1b1612",
                  good="#7cc47a", warn="#f3c25a", bad="#f2695d", key_white="#efe5da", key_black="#1b1612"),
    "honey": dict(bg="#f4ecd8", card="#fcf8ec", card2="#f6efdc", text="#2b2415", muted="#7d6f4f",           # warm cream paper with golden amber highlights
                  accent="#c98a12", accent2="#6b8e3d", line="#e3d7b6", entry="#f9f3e2", rail="#f6eedb",
                  good="#3d8f4f", warn="#b57a00", bad="#c8402f", key_white="#ffffff", key_black="#2b2415"),
    "aurora": dict(bg="#0f1620", card="#16212e", card2="#1e2d3d", text="#e4f1f0", muted="#85a1a8",           # a dark polar night with green and violet highlights
                   accent="#5ee0a0", accent2="#b48cff", line="#29394a", entry="#0b121a", rail="#121c28",
                   good="#5ee0a0", warn="#f2c14e", bad="#ff7487", key_white="#e4f1f0", key_black="#121c28"),
    "opal": dict(bg="#e9eef2", card="#fbfdfe", card2="#eef3f6", text="#1a2630", muted="#5d7080",           # a pearly light look with teal and soft violet
                 accent="#1f95ad", accent2="#7d63cf", line="#d3dde4", entry="#f3f7f9", rail="#f2f6f8",
                 good="#2f9a6b", warn="#b98300", bad="#d4394f", key_white="#ffffff", key_black="#26343f"),
    "mocha": dict(bg="#191411", card="#241c17", card2="#2f251e", text="#f1e6dc", muted="#a8927f",           # a dark roast: coffee browns with cream and caramel
                  accent="#e0a15e", accent2="#c97b63", line="#3a2d24", entry="#130f0c", rail="#1e1814",
                  good="#8fcf8a", warn="#f0c060", bad="#ef7b6c", key_white="#f1e6dc", key_black="#1e1814"),
    "glacier": dict(bg="#e6eef4", card="#f8fbfd", card2="#edf3f8", text="#142331", muted="#587084",           # a clean icy light look: pale blues with a deep sea-blue accent
                    accent="#1b6fb5", accent2="#2fa3a0", line="#cddae5", entry="#f1f6fa", rail="#eef4f8",
                    good="#2c9462", warn="#b17c00", bad="#d1384b", key_white="#ffffff", key_black="#1f3042"),
    "moss": dict(bg="#141711", card="#1d211a", card2="#272c22", text="#e9eddc", muted="#9aa389",           # a deep forest floor: dark olive with lime and amber
                 accent="#b6d94c", accent2="#e3b252", line="#31372a", entry="#10130d", rail="#191d15",
                 good="#9bd86a", warn="#f0c35a", bad="#f0806b", key_white="#e9eddc", key_black="#191d15"),
    "coral": dict(bg="#fbf1ec", card="#fffaf7", card2="#f6e6de", text="#2b1b17", muted="#8a6a60",           # a soft light look: warm cream with coral and teal
                  accent="#e0553f", accent2="#1f9a96", line="#ecd4c9", entry="#fdf6f2", rail="#f8ebe4",
                  good="#3b9a63", warn="#c2830a", bad="#cc3347", key_white="#ffffff", key_black="#3a2420"),
    "ink": dict(bg="#0d0f14", card="#151922", card2="#1d222d", text="#e6e9f0", muted="#8890a0",           # near-black ink with a single electric blue accent
                accent="#4d8dff", accent2="#9fb8ff", line="#252b38", entry="#090b0f", rail="#10131a",
                good="#5fd39a", warn="#f0c35a", bad="#ff7a88", key_white="#e6e9f0", key_black="#10131a"),
    "neon": dict(bg="#0c0714", card="#150d22", card2="#1f1430", text="#f1e9ff", muted="#9a88b8",           # a night club: deep violet-black with hot pink and cyan
                 accent="#ff4fd8", accent2="#35e0ff", line="#2d1d47", entry="#08040f", rail="#10091b",
                 good="#47e8a8", warn="#ffd25a", bad="#ff6b86", key_white="#f1e9ff", key_black="#10091b"),
    "paper": dict(bg="#f4f1ea", card="#fffdf8", card2="#efe9dc", text="#1d1a16", muted="#74695a",           # printed paper: warm white, black ink and one red stamp
                  accent="#d23c32", accent2="#2c5f9e", line="#ddd4c2", entry="#faf7f0", rail="#efeadd",
                  good="#3b8f55", warn="#b87a08", bad="#c62d3b", key_white="#ffffff", key_black="#2a241c"),
    "carbon": dict(bg="#101112", card="#191b1d", card2="#222527", text="#eceeef", muted="#8e969a",           # carbon fibre: neutral black-grey with a hot orange accent
                   accent="#ff7a1a", accent2="#ffc247", line="#2b2f31", entry="#0b0c0d", rail="#141617",
                   good="#6fd08c", warn="#ffc247", bad="#ff6358", key_white="#eceeef", key_black="#141617"),
    "lagoon": dict(bg="#0a1518", card="#10222a", card2="#17323b", text="#e4f3f6", muted="#7ea6ae",           # lagoon: deep sea-green with a bright cyan and a coral second colour
                   accent="#33cfff", accent2="#ff9a6b", line="#1f3f49", entry="#071013", rail="#0d1c22",
                   good="#5fe0a8", warn="#ffc66b", bad="#ff6f6a", key_white="#e4f3f6", key_black="#0d1c22"),
    "light": dict(bg="#e8eaf0", card="#ffffff", card2="#eef0f6", text="#14171f", muted="#5a6275",
                  accent="#0fa87c", accent2="#3a63e0", line="#d9dde8", entry="#f4f5f9", rail="#f6f7fa",
                  good="#1f9d63", warn="#c98500", bad="#e0384a", key_white="#ffffff", key_black="#232734"),
}


LIGHT_LOOKS = {"light", "sand", "rose", "mint", "sky", "peach", "lavender", "copper", "linen", "tide", "dawn", "honey", "opal", "glacier", "coral", "sage", "slate", "paper"}


def look_for_hour(prefs, hour):
    """The look that fits the time of day: a light look from 7 in the morning to 7 in the evening, a dark one otherwise.
    It uses the light and dark looks you used last (Ctrl+T remembers them), else the plain Light and Dark."""
    now = prefs.get("theme", "dark")
    if 7 <= hour < 19:
        return now if now in LIGHT_LOOKS else (prefs.get("light_look") if prefs.get("light_look") in LIGHT_LOOKS else "light")
    return now if now not in LIGHT_LOOKS else (prefs.get("dark_look") if prefs.get("dark_look") in THEMES and prefs.get("dark_look") not in LIGHT_LOOKS else "dark")


def accent_pair(prefs):
    """The two accent colours in use: your own custom colours or a colour scheme you picked, otherwise the two colours of the look itself.
    Returns (main, second, came_from_the_look)."""
    from . import settings
    name = prefs.get("palette", "signal")
    if name == "custom" or prefs.get("palette_pick"):
        return (*settings.palette_colors(prefs), False)
    look = THEMES.get(prefs.get("theme", "dark"), THEMES["dark"])
    return look["accent"], look["accent2"], True


def make_colors(prefs):
    """The colours for the chosen theme (dark or light) and colour scheme."""
    c = dict(THEMES.get(prefs.get("theme", "dark"), THEMES["dark"]))
    accent, accent2, from_look = accent_pair(prefs)
    if prefs.get("theme") == "light" and not from_look:          # a picked scheme gets a little deeper so text and thin lines stay readable on white
        accent, accent2 = mix(accent, "#000000", 0.2), mix(accent2, "#000000", 0.14)
    c["accent"], c["accent2"] = accent, accent2
    c["on_accent"] = on_colour(accent)
    return c


def on_colour(background):
    """Dark text on a light colour, white text on a dark one (so buttons stay readable in every colour scheme)."""
    r, g, b = _rgb(background)
    return "#0a0b0f" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#ffffff"


def severity_color(c, score):
    return c["bad"] if score >= 0.8 else c["warn"] if score >= 0.6 else c["accent2"] if score >= 0.4 else c["good"]


def draw_gauge(cv, cx, cy, r, value, c, width=11):
    """A half-circle meter for how close a match is (0 on the left, 1 on the right): twenty bands from green through amber to red, lit up to `value`,
    with a needle and the percentage in the middle."""
    n = 20
    for i in range(n):
        lo = i / n
        col = severity_color(c, lo + 0.5 / n)
        lit = lo + 0.5 / n <= value
        cv.create_arc(cx - r, cy - r, cx + r, cy + r, start=180 - (i + 1) * 180 / n + 0.8, extent=180 / n - 1.6, style="arc", width=width,
                      outline=col if lit else mix(c["card"], col, 0.18))
    ang = math.pi * (1 - max(0.0, min(1.0, value)))
    cv.create_line(cx, cy, cx + math.cos(ang) * (r - width - 4), cy - math.sin(ang) * (r - width - 4), fill=c["text"], width=3, capstyle="round")
    cv.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, fill=c["text"], outline="")


def asset(name):
    """Path of a picture shipped with the app (inside the built app, or the assets folder when run from source)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "assets", name)


def set_window_icon(root, accent="#7c6cff", accent2="#22c1c3"):
    """Give the window, the Dock/taskbar and Alt-Tab the FirstNote icon, painted in the user's colours."""
    if os.name == "nt":
        try:    # tell Windows this is its own app, so the taskbar shows our icon and not Python's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("app.firstnote.FirstNote")
        except (AttributeError, OSError):
            pass
        try:
            root.iconbitmap(default=asset("icon.ico"))
        except tk.TclError:
            pass
    try:
        from . import icon
        root._icon_image = tk.PhotoImage(master=root, data=icon.tk_data(accent, accent2, 512 if sys.platform == "darwin" else 256))   # the Dock is big and sharp on a Mac
    except Exception:                                                       # no numpy mask file: use the picture as shipped
        try:
            root._icon_image = tk.PhotoImage(file=asset("icon-256.png"))
        except tk.TclError:
            return                                                          # a missing icon is never worth a crash
    try:
        root.iconphoto(True, root._icon_image)                              # keep a reference so it isn't dropped
    except tk.TclError:
        pass


def wheel_pixels(num, delta, platform):
    """How many pixels to scroll for one mouse wheel or trackpad event (positive = down).

    Windows sends multiples of 120 per notch (smaller steps from a precision touchpad), a Mac sends small
    numbers that grow when you flick, and Linux sends button 4 (up) and 5 (down).
    """
    if num == 4:
        return -60
    if num == 5:
        return 60
    if platform == "darwin":
        return -max(-40, min(40, delta * 6))
    return -max(-240, min(240, int(delta / 120 * 60)))


def rounded(cv, x0, y0, x1, y1, r, **kw):
    """A rounded rectangle on a canvas (Tk has none built in), drawn as a smoothed polygon."""
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
           x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return cv.create_polygon(pts, smooth=True, **kw)


def mix(a, b, t):
    """The colour a fraction t of the way from colour a to colour b (both '#rrggbb')."""
    ca, cb = _rgb(a), _rgb(b)
    return "#%02x%02x%02x" % tuple(int(ca[i] + (cb[i] - ca[i]) * t) for i in range(3))


def gradient(cv, x0, y0, x1, y1, c1, c2, steps=28, vertical=False, **kw):
    """A smooth blend from colour c1 to colour c2 across a rectangle, drawn as a few bands (cheap, and the same on every system)."""
    n = max(2, min(steps, int((y1 - y0) if vertical else (x1 - x0))))
    for i in range(n):
        col = mix(c1, c2, i / (n - 1))
        if vertical:
            cv.create_rectangle(x0, y0 + (y1 - y0) * i / n, x1, y0 + (y1 - y0) * (i + 1) / n + 1, fill=col, outline="", **kw)
        else:
            cv.create_rectangle(x0 + (x1 - x0) * i / n, y0, x0 + (x1 - x0) * (i + 1) / n + 1, y1, fill=col, outline="", **kw)


class FlatButton(tk.Canvas):
    """A button that looks the same on Mac, Windows and Linux, and lights up under the mouse.

    kind: "primary" (solid accent), "secondary" (quiet panel button), "ghost" (text only) or "danger"."""

    def __init__(self, parent, text, command, app, kind="primary", glyph=None, **kw):
        self.app, self.kind, self.command, self.text, self.state, self.glyph = app, kind, command, text, "normal", glyph
        font = app.f_button
        super().__init__(parent, width=font.measure(text) + 32 + (16 if glyph else 0), height=font.metrics("linespace") + 14,
                         highlightthickness=0, bd=0, bg=parent["bg"], cursor="hand2", takefocus=1)
        self.focused = False
        self.bind("<Button-1>", lambda e: self.state == "normal" and self.command())
        self.bind("<Enter>", lambda e: self.paint(hover=True))
        self.bind("<Leave>", lambda e: self.paint())
        self.bind("<FocusIn>", lambda e: self._focus(True))               # Tab reaches the button; Enter or Space presses it
        self.bind("<FocusOut>", lambda e: self._focus(False))
        for key in ("<Return>", "<space>"):
            self.bind(key, self._press_key)
        self.paint()

    def _focus(self, on):
        self.focused = on
        self.paint()

    def _press_key(self, e):
        if self.state == "normal":
            self.command()
        return "break"

    def paint(self, hover=False):
        c = self.app.c
        self.delete("all")
        w, h = int(self["width"]), int(self["height"])
        if self.state == "disabled":
            fill, fg, edge = c["card"], mix(c["muted"], c["bg"], 0.4), c["line"]
        elif self.kind == "primary":
            fill = mix(c["accent"], "#ffffff", 0.16) if hover else c["accent"]
            fg, edge = c["on_accent"], fill
        elif self.kind == "danger":
            fill, fg = (mix(c["card2"], c["bad"], 0.3) if hover else c["card2"]), c["bad"]
            edge = mix(c["line"], c["bad"], 0.5)
        elif self.kind == "ghost":
            fill, fg = (c["card2"] if hover else c["bg"]), c["text"] if hover else c["muted"]
            edge = fill
        else:
            fill, fg = (mix(c["card2"], c["accent"], 0.14) if hover else c["card2"]), c["text"]
            edge = c["accent"] if hover else c["line"]
        rounded(self, 1, 1, w - 1, h - 1, 10, fill=fill, outline=c["accent2"] if self.focused else edge, width=3 if self.focused else 1)      # a thick ring shows where the keyboard is
        if self.state == "normal":                          # a bevel: a light line along the top and a dark one along the bottom, so buttons look raised
            self.create_line(10, 2, w - 10, 2, fill=mix(fill, "#ffffff", 0.22 if self.kind == "primary" else 0.10))
            self.create_line(10, h - 3, w - 10, h - 3, fill=mix(fill, "#000000", 0.20 if self.kind == "primary" else 0.06))
        if self.glyph:                                      # a small drawn symbol before the words (play triangle, stop square, record dot)
            gx, gy = 16, h / 2
            if self.glyph == "play":
                self.create_polygon(gx - 4, gy - 6, gx - 4, gy + 6, gx + 6, gy, fill=fg, outline="")
            elif self.glyph == "stop":
                self.create_rectangle(gx - 5, gy - 5, gx + 5, gy + 5, fill=fg, outline="")
            elif self.glyph == "record":
                self.create_oval(gx - 5, gy - 5, gx + 5, gy + 5, fill="#ff4b5c", outline="")
            self.create_text(w / 2 + 11, h / 2, text=self.text, fill=fg, font=self.app.f_button)
        else:
            self.create_text(w / 2, h / 2, text=self.text, fill=fg, font=self.app.f_button)

    def configure(self, cnf=None, **kw):
        if "state" in kw or "text" in kw:
            self.state = kw.pop("state", self.state)
            self.text = kw.pop("text", self.text)
            self.paint()
        if cnf or kw:
            super().configure(cnf, **kw)

    config = configure


def draw_glyph(cv, name, cx, cy, s, colour, width=2):
    """Small line icons for the side rail, drawn in code (no image files). s is the half-size in pixels."""
    k = dict(fill=colour, width=width, capstyle="round", joinstyle="round")
    if name == "check":                                           # a ring with a tick
        cv.create_oval(cx - s, cy - s, cx + s, cy + s, outline=colour, width=width)
        cv.create_line(cx - s * 0.45, cy, cx - s * 0.1, cy + s * 0.4, cx + s * 0.5, cy - s * 0.35, **k)
    elif name == "write":                                         # a pencil
        cv.create_line(cx - s * 0.7, cy + s * 0.7, cx - s * 0.7, cy + s * 0.3, cx + s * 0.4, cy - s * 0.8, cx + s * 0.8, cy - s * 0.4,
                       cx - s * 0.3, cy + s * 0.7, cx - s * 0.7, cy + s * 0.7, **k)
    elif name == "studio":                                        # three sliders
        for i, (x, y) in enumerate(((-0.6, 0.25), (0, -0.35), (0.6, 0.4))):
            cv.create_line(cx + x * s, cy - s, cx + x * s, cy + s, fill=mix(colour, "#000000", 0.45), width=width, capstyle="round")
            cv.create_rectangle(cx + x * s - 3.5, cy + y * s - 2.5, cx + x * s + 3.5, cy + y * s + 2.5, fill=colour, outline=colour)
    elif name == "record":                                        # a microphone: a capsule on a stand
        cv.create_oval(cx - s * 0.4, cy - s, cx + s * 0.4, cy + s * 0.25, outline=colour, width=width)
        cv.create_arc(cx - s * 0.8, cy - s * 0.45, cx + s * 0.8, cy + s * 0.75, start=200, extent=140, style="arc", outline=colour, width=width)
        cv.create_line(cx, cy + s * 0.75, cx, cy + s, **k)
    elif name == "learn":                                         # a graduation cap
        cv.create_polygon(cx - s, cy - s * 0.3, cx, cy - s * 0.85, cx + s, cy - s * 0.3, cx, cy + s * 0.25, outline=colour, fill="", width=width)
        cv.create_line(cx - s * 0.55, cy + s * 0.05, cx - s * 0.55, cy + s * 0.55, cx, cy + s * 0.85, cx + s * 0.55, cy + s * 0.55, cx + s * 0.55, cy + s * 0.05, **k)
    elif name == "library":                                       # a stack of records
        for i in range(3):
            y = cy - s * 0.7 + i * s * 0.7
            cv.create_line(cx - s, y, cx + s, y, **k)
    elif name == "history":                                       # a clock
        cv.create_oval(cx - s, cy - s, cx + s, cy + s, outline=colour, width=width)
        cv.create_line(cx, cy - s * 0.55, cx, cy, cx + s * 0.45, cy + s * 0.25, **k)
    elif name == "help":                                          # a ring with a question mark
        cv.create_oval(cx - s, cy - s, cx + s, cy + s, outline=colour, width=width)
        cv.create_text(cx, cy + 1, text="?", fill=colour, font=("Helvetica", int(s * 1.1), "bold"))
    elif name == "settings":                                      # a gear
        cv.create_oval(cx - s * 0.45, cy - s * 0.45, cx + s * 0.45, cy + s * 0.45, outline=colour, width=width)
        for i in range(8):
            ang = i * math.pi / 4
            cv.create_line(cx + math.cos(ang) * s * 0.7, cy + math.sin(ang) * s * 0.7, cx + math.cos(ang) * s, cy + math.sin(ang) * s, **k)


class Tip:
    """A small label that appears beside a widget after the pointer rests on it for a moment (used for the icons of the slim side rail)."""

    def __init__(self, widget, app, text_fn, delay=500):
        self.widget, self.app, self.text_fn, self.delay, self.job, self.win = widget, app, text_fn, delay, None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<Button-1>", self.hide, add="+")

    def _enter(self, _e=None):
        self.hide()
        if self.text_fn():
            self.job = self.widget.after(self.delay, self.show)

    def show(self):
        self.job = None
        text = self.text_fn()
        if not text:
            return
        c = self.app.c
        try:
            win = self.win = tk.Toplevel(self.widget)
            win.wm_overrideredirect(True)
            win.configure(bg=c["line"])
            tk.Label(win, text=text, font=self.app.f_small, bg=c["card2"], fg=c["text"], padx=8, pady=3).pack(padx=1, pady=1)
            win.wm_geometry(f"+{self.widget.winfo_rootx() + self.widget.winfo_width() + 6}+{self.widget.winfo_rooty() + 8}")
        except tk.TclError:
            self.win = None

    def hide(self, _e=None):
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except (tk.TclError, ValueError):
                pass
            self.job = None
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None


class NavItem(tk.Canvas):
    """One entry of the side rail: an icon and a name, with an accent bar when it is the open page."""

    def __init__(self, parent, app, key, label, command):
        self.app, self.key, self.label, self.command = app, key, label, command
        self.fg, self.on, self.hover = app.c["muted"], False, False
        super().__init__(parent, height=40, highlightthickness=0, bd=0, bg=app.c["rail"], cursor="hand2")
        self.bind("<Button-1>", lambda e: command(key))
        self.bind("<Enter>", lambda e: self._set(hover=True))
        self.bind("<Leave>", lambda e: self._set(hover=False))
        self.bind("<Configure>", lambda e: self.paint())
        self.tip = Tip(self, app, lambda: self.label if app.prefs.get("slim_rail") else "")        # in the slim rail the name shows when you rest on the icon

    def _set(self, hover=None, on=None):
        if hover is not None:
            self.hover = hover
        if on is not None:
            self.on = on
        self.paint()

    def paint(self):
        c = self.app.c
        self.delete("all")
        w = max(self.winfo_width(), 2)
        colour = c["text"] if self.on else (c["text"] if self.hover else c["muted"])
        if self.on or self.hover:
            rounded(self, 2, 2, w - 2, 38, 12, fill=mix(c["rail"], c["accent"], 0.20) if self.on else c["card2"],
                    outline=mix(c["rail"], c["accent"], 0.45) if self.on else "")
        if self.on:
            rounded(self, 0, 9, 5, 31, 2, fill=c["accent"], outline="")
        draw_glyph(self, self.key, 24, 20, 8, c["accent"] if self.on else colour)
        if not self.app.prefs.get("slim_rail"):
            self.create_text(46, 20, text=self.label, anchor="w", fill=colour, font=self.app.f_body)


class FlatScrollbar(tk.Canvas):
    """A slim scrollbar drawn in the app's colours (the system one stays bright white in the dark theme on a Mac)."""

    def __init__(self, master, command, c, **kw):
        super().__init__(master, width=12, bg=c["bg"], highlightthickness=0, bd=0, **kw)
        self.command, self.c = command, c
        self.lo, self.hi = 0.0, 1.0
        self._grab = None
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "_grab", None))

    def set(self, lo, hi):
        self.lo, self.hi = float(lo), float(hi)
        self._draw()

    def _draw(self):
        self.delete("all")
        h = max(self.winfo_height(), 1)
        y0, y1 = 2 + self.lo * (h - 4), 2 + self.hi * (h - 4)
        rounded(self, 3, y0, 9, max(y1, y0 + 18), 3, fill=mix(self.c["bg"], self.c["muted"], 0.55), outline="")

    def _press(self, e):
        h = max(self.winfo_height(), 1)
        frac = e.y / h
        if self.lo <= frac <= self.hi:
            self._grab = frac - self.lo
        else:
            self._grab = (self.hi - self.lo) / 2
            self._drag(e)

    def _drag(self, e):
        if self._grab is None:
            return
        h = max(self.winfo_height(), 1)
        self.command("moveto", min(max(e.y / h - self._grab, 0.0), 1.0))


HEADER_H = 68


class App:
    def __init__(self, root):
        from . import settings
        from .library import Library
        self.root = root
        self._ui_queue = queue.Queue()
        self.lib_path = Library().path
        self.prefs = settings.load()
        if self.prefs.get("follow_clock"):                  # the look follows the time of day (see Settings > Comfort)
            self.prefs["theme"] = look_for_hour(self.prefs, time.localtime().tm_hour)
        self.c = make_colors(self.prefs)
        self.contour = ""
        self.wave_phase = 0.0
        self._busy, self._progress_exact = 0, False
        self.rec_active = False
        self.rec_listening = False
        self.rec_mode = None             # None, "count" (count-in), "listen" (level and tuner only) or "record"
        self.recorder = None
        self.rec_samples = None
        self.takes, self.take_count = [], 0
        self.rec_settings = {"device": "Default input", "mode": "one", "gain": 0, "count": "0", "click": "0", "clean": "off", "bpm": 100}
        self.page_name = "check"
        self.came_from = "check"
        self.project = None            # the Studio song (made when the Studio page first opens)
        self.studio = None
        root.title(f"FirstNote Studio {__version__}")
        set_window_icon(root, *accent_pair(self.prefs)[:2])
        root.geometry(clean_geometry(self.prefs.get("window"), root.winfo_screenwidth(), root.winfo_screenheight()) or "1060x760")
        root.minsize(1040, 740)
        root.protocol("WM_DELETE_WINDOW", self.quit)

        base = tkfont.nametofont("TkDefaultFont").actual("family")
        self.f_title = tkfont.Font(family=base, size=21, weight="bold")
        self.f_h2 = tkfont.Font(family=base, size=16, weight="bold")
        self.f_body = tkfont.Font(family=base, size=12)
        self.f_small = tkfont.Font(family=base, size=11)
        self.f_caption = tkfont.Font(family=base, size=10, weight="bold")
        self.f_button = tkfont.Font(family=base, size=12, weight="bold")
        self.f_lcd = tkfont.Font(family="Menlo" if sys.platform == "darwin" else "Consolas" if os.name == "nt" else "DejaVu Sans Mono", size=15, weight="bold")
        self.f_mono = tkfont.Font(family="Menlo" if sys.platform == "darwin" else "Consolas" if os.name == "nt" else "DejaVu Sans Mono", size=13)

        self.apply_text_size()

        self.status_log = []           # the last messages shown in the bar at the bottom (Settings > Comfort > Recent messages)
        self.query = tk.StringVar()
        self.status_text = tk.StringVar(value="Ready. Your music stays on this computer.")
        self.header_icon = None
        self._make_header_icon()
        self.build()
        self._animate()
        self._drain_ui_queue()
        self.background(self._startup)
        # Files dropped on the app icon (Mac) or passed when opening the app (all systems).
        root.createcommand("::tk::mac::OpenDocument", lambda *paths: self.open_paths(paths))
        files = [a for a in sys.argv[1:] if os.path.isfile(a)]
        if files:
            root.after(300, lambda: self.open_paths(files))

    # ---------- layout ----------

    def build(self):
        for w in self.root.winfo_children():
            if not isinstance(w, tk.Toplevel):          # keep open windows (recorder, sound browser) when the look changes
                w.destroy()
        c = self.c
        self.root.configure(bg=c["bg"])
        self.header = tk.Canvas(self.root, height=HEADER_H, highlightthickness=0, bd=0, bg=c["bg"])
        self.header.pack(fill="x")
        self.header.bind("<Configure>", lambda e: self.draw_header())

        self._workspace = False
        body = self.body = tk.Frame(self.root, bg=c["bg"])
        body.pack(fill="both", expand=True)
        self.sidebar = tk.Frame(body, bg=c["rail"], width=self.rail_width())
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        self.rail_line = tk.Frame(body, bg=c["line"], width=1)
        self.rail_line.pack(side="left", fill="y")
        self.nav, self.nav_strip = {}, {}
        tk.Frame(self.sidebar, bg=c["rail"], height=14).pack()
        captions = {"check": "CHECK", "write": "CREATE", "learn": "LEARN", "library": "YOUR THINGS", "help": "THE APP"}
        for key, label in [("check", "Check a song"), ("write", "Write notes"),
                           ("studio", "FirstNote Studio"), ("record", "Record"), ("learn", "Learn"), ("library", "Song library"), ("history", "History"),
                           ("help", "Help"), ("settings", "Settings")]:
            if key in captions and not self.prefs.get("slim_rail"):             # small group names between the pages (they go away in the slim rail)
                tk.Label(self.sidebar, text=captions[key], anchor="w", font=self.f_caption, bg=c["rail"], fg=mix(c["muted"], c["rail"], 0.35)).pack(fill="x", padx=18, pady=(8, 1))
            elif key in captions:
                tk.Frame(self.sidebar, bg=c["line"], height=1).pack(fill="x", padx=14, pady=(7, 5))
            item = NavItem(self.sidebar, self, key, label, self.show_page)
            item.pack(fill="x", padx=10, pady=1)
            self.nav[key] = item
        tk.Label(self.sidebar, text="●" if self.prefs.get("slim_rail") else "●  LOCAL ONLY\nYour music stays on\nthis computer.", justify="left", anchor="w",
                 font=self.f_small, bg=c["rail"], fg=c["muted"]).pack(side="bottom", anchor="w", padx=22 if self.prefs.get("slim_rail") else 16, pady=14)

        # The page area scrolls when a page is taller than the window.
        outer = self.outer = tk.Frame(body, bg=c["bg"])
        outer.pack(side="left", fill="both", expand=True, padx=(18, 8), pady=18)
        self.scroll = tk.Canvas(outer, bg=c["bg"], highlightthickness=0, bd=0, yscrollincrement=1)
        self.scrollbar = FlatScrollbar(outer, self.scroll.yview, c)
        self.scroll.configure(yscrollcommand=self.scrollbar.set)
        self.scroll.pack(side="left", fill="both", expand=True)
        self.main = tk.Frame(self.scroll, bg=c["bg"])
        self.main_window = self.scroll.create_window((0, 0), window=self.main, anchor="nw")
        self.main.bind("<Configure>", lambda e: self._fit_scroll())
        self.scroll.bind("<Configure>", lambda e: (self.scroll.itemconfig(self.main_window, width=e.width),
                                                   self._fit_scroll()))
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind_all(ev, self._on_wheel)
        for ev in ("<Shift-MouseWheel>", "<Shift-Button-4>", "<Shift-Button-5>"):
            self.root.bind_all(ev, self._ignore_sideways)
        self._bind_shortcuts()
        self._autosave_job = self.root.after(self.autosave_ms() or self.AUTOSAVE_MS, self.autosave_tick)
        self.root.bind("<Configure>", self._root_resized, add="+")
        self.root.bind("<KeyPress>", self._on_key, add="+")
        self.root.bind_all("<Button-1>", self._release_focus, add="+")
        self.root.bind("<Escape>", lambda e: self.root.focus_set())

        status = tk.Frame(self.root, bg=c["card"])
        status.pack(fill="x", side="bottom")
        hair = tk.Canvas(status, height=2, bg=c["card"], highlightthickness=0, bd=0)
        hair.pack(fill="x", side="top")
        hair.bind("<Configure>", lambda e, cv=hair: (cv.delete("all"), gradient(cv, 0, 0, e.width, 2, mix(c["card"], c["accent"], 0.5), mix(c["card"], c["accent2"], 0.5), steps=40)))
        bar = tk.Label(status, textvariable=self.status_text, anchor="w", font=self.f_small, cursor="hand2",
                       bg=c["card"], fg=c["muted"], padx=16, pady=6)
        bar.pack(side="left", fill="x", expand=True)
        bar.bind("<Button-1>", lambda e: self.show_messages())                    # click the bar to read the last messages again
        self.progress = tk.Canvas(status, width=180, height=6, bg=c["line"], highlightthickness=0)
        self.progress.pack(side="right", padx=16)
        self.show_page(self.page_name)

    def _fit_scroll(self):
        """Show the scrollbar only when the page is taller than the window."""
        self.scroll.configure(scrollregion=self.scroll.bbox("all"))
        if self.main.winfo_reqheight() > self.scroll.winfo_height():
            self.scrollbar.pack(side="right", fill="y")
        else:
            self.scrollbar.pack_forget()
            self.scroll.yview_moveto(0)

    def _on_wheel(self, event):
        """Scroll the page. Only for the main window, and not over a box that scrolls itself."""
        if event.widget.winfo_toplevel() is not self.root or event.widget.winfo_class() in ("Listbox", "Text"):
            return
        if self.main.winfo_reqheight() <= self.scroll.winfo_height():
            return
        px = wheel_pixels(getattr(event, "num", 0), event.delta, sys.platform)
        if px:
            self.scroll.yview_scroll(px, "units")       # the canvas counts in single pixels (see build)

    def _release_focus(self, event):
        """Clicking anywhere that isn't a text box takes the cursor out of the last text box,
        so the keyboard piano (A S D F...) and shortcuts work again."""
        try:
            if event.widget.winfo_toplevel() is self.root and event.widget.winfo_class() not in ("Entry", "Text", "Listbox"):
                self.root.focus_set()
        except (tk.TclError, AttributeError):    # the clicked widget was already gone (Tk then passes its name as text)
            pass

    def _ignore_sideways(self, event):
        return "break"                                   # a sideways swipe must not scroll the page up and down

    LOGO_SIZE = 52                                       # how big the logo is in the top bar (pixels)

    def _make_header_icon(self):
        """The logo in the top bar. On a Mac it is drawn with vector lines (sharp on Retina screens, see logo.py); elsewhere it is a
        picture made at exactly the size shown from the 512 px artwork, so it is never stretched or thinned out."""
        from . import icon, settings
        accent, accent2 = accent_pair(self.prefs)[:2]
        self.header_icon = None
        if sys.platform == "darwin":
            return
        try:
            self.header_icon = tk.PhotoImage(master=self.root, data=icon.tk_data(accent, accent2, self.LOGO_SIZE, tile_only=True))
        except Exception:
            self.header_icon = None

    def logo_canvas(self, parent, size, bg):
        """A small logo of exactly size x size pixels for any page. On a Mac it is drawn as vector shapes (sharp on Retina screens);
        elsewhere it is a picture rendered at exactly this size (never a bigger picture shrunk by dropping pixels, which looks pixelated)."""
        from . import icon, settings
        accent, accent2 = accent_pair(self.prefs)[:2]
        cv = tk.Canvas(parent, width=size, height=size, bg=bg, bd=0, highlightthickness=0)
        cv.logo_image = None
        if sys.platform == "darwin":
            from . import logo
            logo.draw(cv, 0, 0, size, accent, accent2)
        else:
            cv.logo_image = tk.PhotoImage(master=self.root, data=icon.tk_data(accent, accent2, size, tile_only=True))
            cv.create_image(0, 0, image=cv.logo_image, anchor="nw")
        return cv

    def refresh_icon(self):
        """Repaint the window icon and the header icon in the current colours."""
        from . import settings
        set_window_icon(self.root, *accent_pair(self.prefs)[:2])
        self._make_header_icon()
        self.draw_header()

    def draw_header(self):
        """The top bar: the logo, the name, the version, and a quiet level display that moves (drawn in code, no image files)."""
        cv, c = self.header, self.c
        cv.delete("all")
        cv.configure(bg=c["bg"])
        w, h = max(cv.winfo_width(), 2), HEADER_H
        gradient(cv, 0, 0, w * 0.55, h, mix(c["bg"], c["accent"], 0.22), c["bg"], steps=36)                 # a soft wash of the first accent colour on the left...
        gradient(cv, w * 0.55, 0, w, h, c["bg"], mix(c["bg"], c["accent2"], 0.18), steps=30)                # ...fading to the second accent on the right
        if getattr(self, "header_icon", None):
            cv.create_image(20, 8, image=self.header_icon, anchor="nw")
            left = 20 + self.LOGO_SIZE + 12
        elif sys.platform == "darwin":
            from . import logo
            logo.draw(cv, 20, 8, self.LOGO_SIZE, c["accent"], c["accent2"])
            left = 20 + self.LOGO_SIZE + 12
        else:
            left = 24
        cv.create_text(left, 25, text="FirstNote", anchor="w", fill=c["text"], font=self.f_title)
        x = left + self.f_title.measure("FirstNote") + 8
        cv.create_text(x, 25, text="STUDIO", anchor="w", fill=c["accent"], font=self.f_button)
        cv.create_text(left + 1, 49, text="Make sure your music is all yours.", anchor="w", fill=c["muted"], font=self.f_small)
        x += self.f_button.measure("STUDIO") + 14
        chip = f"v{__version__}"
        rounded(cv, x, 15, x + self.f_small.measure(chip) + 18, 35, 10, fill=c["card"], outline=c["line"])
        cv.create_text(x + 9, 25, text=chip, anchor="w", fill=c["muted"], font=self.f_small)
        gradient(cv, 0, h - 3, w, h - 1, c["accent"], c["accent2"], steps=60)                              # a line of colour under the bar
        cv.create_rectangle(0, h - 1, w, h, fill=c["line"], outline="")
        if self.rec_active:  # impossible to miss: a red banner whenever the microphone is open
            cv.create_rectangle(0, 0, w, h - 2, fill="#d6283b", outline="")
            say = "●  MICROPHONE ON  -  not recording" if self.rec_listening else "●  RECORDING  -  the microphone is on"
            cv.create_text(w / 2, h / 2, text=say, fill="#ffffff", font=self.f_h2)
        self.draw_wave()

    def draw_wave(self):
        """A row of thin level bars on the right of the top bar that move slowly. Cheap: only these bars are redrawn."""
        cv, c = self.header, self.c
        cv.delete("wave")
        if self.rec_active:
            return
        w = max(cv.winfo_width(), 2)
        n, gap = 34, 8
        x0 = w - 24 - n * gap
        if x0 < 460:
            return
        for i in range(n):
            env = math.sin(math.pi * (i + 0.5) / n)
            v = 0.5 + 0.5 * math.sin(i * 0.55 + self.wave_phase) * math.cos(i * 0.21 - self.wave_phase * 0.6)
            hh = 3 + 26 * env * v
            cv.create_line(x0 + i * gap, HEADER_H / 2 - hh / 2, x0 + i * gap, HEADER_H / 2 + hh / 2,
                           fill=mix(c["accent2"], c["accent"], i / n), width=3, capstyle="round", tags="wave")

    def _animate(self):
        """Move the header wave a little, about 15 times a second, and pulse the progress bar while work is running."""
        try:
            if not self.rec_active and not self.prefs.get("calm_header"):                # keep the recording banner (or a calm header) perfectly still
                self.wave_phase += 0.18
                self.draw_wave()
            self._pulse_progress()
            self._anim_id = self.root.after(70, self._animate)
        except tk.TclError:
            pass                                              # the window was closed

    def _pulse_progress(self):
        if self._busy > 0 and not self._progress_exact:
            self.progress.delete("all")
            x = (time.time() * 220) % 260 - 80
            rounded(self.progress, max(0, x), 0, min(180, x + 80), 6, 3, fill=self.c["accent"], outline="")

    def card(self, parent, **pack):
        """A rounded card. Returns the frame inside it; put your widgets there."""
        c = self.c
        outer = tk.Canvas(parent, bg=parent["bg"], highlightthickness=0, bd=0, height=40)
        snug, gap = DENSITIES.get(self.prefs.get("density"), DENSITIES["normal"])
        inner = tk.Frame(outer, bg=c["card"], padx=snug[0], pady=snug[1])
        pad = 8
        win = outer.create_window(pad, pad, window=inner, anchor="nw")

        def redraw(_=None):
            w = max(outer.winfo_width(), 2)
            h = inner.winfo_reqheight() + 2 * pad
            outer.delete("bg")
            rounded(outer, 3, 4, w - 1, h, 14, fill=mix(c["bg"], "#000000", 0.30), outline="", tags="bg")          # a soft shadow below and to the right
            rounded(outer, 1, 1, w - 3, h - 3, 14, fill=c["card"], outline=c["line"], tags="bg")
            gradient(outer, 18, 1, max(20, w - 20), 3, mix(c["card"], c["accent"], 0.55), mix(c["card"], c["accent2"], 0.55), steps=24, tags="bg")      # a thin colour edge along the top
            outer.tag_lower("bg")
            outer.itemconfig(win, width=max(w - 2 * pad - 2, 2))
            outer.configure(height=h, width=inner.winfo_reqwidth() + 2 * pad)   # so the page knows how wide it needs to be

        outer.bind("<Configure>", redraw)
        inner.bind("<Configure>", redraw)
        opts = dict(fill="x", pady=(0, gap))
        opts.update(pack)
        outer.pack(**opts)
        return inner

    def label(self, parent, text, kind="body", **kw):
        c = self.c
        font = {"h2": self.f_h2, "body": self.f_body, "small": self.f_small}[kind]
        return tk.Label(parent, text=text, font=font, bg=kw.pop("bg", parent["bg"]),
                        fg=c["muted"] if kind == "small" else c["text"], justify="left", anchor="w", **kw)

    def caption(self, parent, text, **kw):
        """A small upper-case heading for a panel (the quiet kind used all over the new look)."""
        c = self.c
        return tk.Label(parent, text=text.upper(), font=self.f_caption, bg=kw.pop("bg", parent["bg"]), fg=c["muted"], anchor="w", **kw)

    def segment(self, parent, options, var, command=None, width=None):
        """A row of buttons where exactly one is on (like a hardware switch). options: [(value, label)]. Returns the frame."""
        c = self.c
        box = tk.Frame(parent, bg=c["entry"], padx=2, pady=2, highlightthickness=1, highlightbackground=c["line"])
        chips = {}

        def paint(*_):
            try:
                if not box.winfo_exists():
                    return
                for val, chip in chips.items():
                    on = val == var.get()
                    chip.config(bg=c["accent"] if on else c["entry"], fg=c["on_accent"] if on else c["muted"])
            except tk.TclError:
                pass                      # the switch was closed while the variable changed

        for val, label in options:
            chip = tk.Label(box, text=label, cursor="hand2", font=self.f_small, padx=9 if width is None else 0, width=width or 0, pady=3)
            chip.pack(side="left", padx=1)
            chip.bind("<Button-1>", lambda e, v=val: (var.set(v), command() if command else None))
            chips[val] = chip
        trace = var.trace_add("write", paint)
        box.bind("<Destroy>", lambda e: var.trace_remove("write", trace) if e.widget is box else None, add="+")
        paint()
        return box

    def dropdown(self, parent, values, var, command=None):
        """A drop-down that is drawn in the app's colours (the native Mac one is a light grey control). Returns the button."""
        widest = max((self.f_button.measure(f"{v}  \u25be") for v in values), default=60)
        btn = FlatButton(parent, f"{var.get()}  \u25be", lambda: None, self, kind="secondary")
        btn.configure(width=widest + 32)

        def show():
            menu = tk.Menu(btn, tearoff=0, font=self.f_small)
            for v in values:
                menu.add_command(label=v, command=lambda v=v: pick(v))
            menu.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())

        def pick(v):
            var.set(v)
            if command:
                command(v)

        def paint(*_):
            try:
                if btn.winfo_exists():
                    btn.configure(text=f"{var.get()}  \u25be")
            except tk.TclError:
                pass

        btn.command = show
        trace = var.trace_add("write", paint)
        btn.bind("<Destroy>", lambda e: var.trace_remove("write", trace) if e.widget is btn else None, add="+")
        return btn

    def popup_menu(self, items, event):
        """Open a menu of [(label, command)] (None = a line) where the pointer is."""
        if not items:
            return
        menu = self._build_menu(self.root, items)
        self._last_menu = menu                                           # (tests look at it)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _build_menu(self, parent, items):
        """A Tk menu from [(label, command)]; a command that is a list of items becomes a sub-menu."""
        menu = tk.Menu(parent, tearoff=0, font=self.f_small)
        for item in items:
            if item is None:
                menu.add_separator()
            elif isinstance(item[1], list):
                menu.add_cascade(label=item[0], menu=self._build_menu(menu, item[1]))
            else:
                menu.add_command(label=item[0], command=item[1])
        return menu

    def bind_context(self, widget, build):
        """Right-click (Mac: also Control-click and the two-finger click) opens a menu. build(event) returns [(label, command)] with None for a line."""
        def show(event):
            self.popup_menu(build(event), event)
            return "break"
        for seq in ("<Button-3>", "<Button-2>", "<Control-Button-1>"):
            widget.bind(seq, show, add="+")

    def entry(self, parent, var, width=30, font=None):
        c = self.c
        return tk.Entry(parent, textvariable=var, width=width, font=font or self.f_body, bg=c["entry"], fg=c["text"],
                        insertbackground=c["text"], relief="flat", highlightthickness=1,
                        highlightbackground=c["line"], highlightcolor=c["accent"])

    def set_workspace(self, on):
        """The Studio uses the whole window: the big header and the side list step aside."""
        if on == self._workspace:
            return
        self._workspace = on
        if on:
            self.header.pack_forget()
            self.sidebar.pack_forget()
            self.rail_line.pack_forget()
            self.outer.pack_configure(padx=(14, 6), pady=10)
        else:
            self.header.pack(fill="x", before=self.body)
            self.sidebar.pack(side="left", fill="y", before=self.outer)
            self.rail_line.pack(side="left", fill="y", before=self.outer)
            self.outer.pack_configure(padx=(18, 8), pady=18)
            self.draw_header()

    def leave_studio(self):
        self.show_page(self.came_from if self.came_from != "studio" else "check")

    def show_page(self, key):
        if key != self.page_name:
            self.came_from = self.page_name
            view = getattr(self, "record_view", None)
            if self.page_name == "record" and view is not None:
                view.leave()                              # the microphone never stays on behind another page
                self.record_view = None
        self.set_workspace(key == "studio")
        self.page_name = key
        for k, b in self.nav.items():
            b._set(on=(k == key))
        for w in self.main.winfo_children():
            w.destroy()
        self.scroll.yview_moveto(0)
        if key in self.HERO:
            self.hero(key)
        getattr(self, f"page_{key}")()

    HERO = {"check": ("Check a song", "Find out whether your melody sounds like someone else's, before you release it."),
            "write": ("Write notes", "Type a melody, chords and a beat, hear it, and save it to the Studio."),
            "learn": ("Learn", "Train your ear and learn the basics of music in short, friendly drills."),
            "library": ("Song library", "The open and public-domain songs your checks are compared against."),
            "history": ("History", "Your earlier checks, kept on this computer only."),
            "help": ("Help", "Answers, shortcuts and what to do if something goes wrong."),
            "settings": ("Settings", "Make FirstNote Studio look and behave the way you like.")}

    def hero(self, key):
        """A wide banner at the top of a page: the page's name, one friendly line about it, and its icon drawn big."""
        c = self.c
        title, line = self.HERO[key]
        cv = tk.Canvas(self.main, height=88, bg=c["bg"], highlightthickness=0, bd=0)
        cv.pack(fill="x", pady=(0, 14))

        def draw(_e=None):
            cv.delete("all")
            w = max(cv.winfo_width(), 2)
            rounded(cv, 1, 1, w - 3, 85, 16, fill=mix(c["bg"], c["accent"], 0.10), outline=mix(c["line"], c["accent"], 0.25))
            gradient(cv, 18, 85 - 3, max(20, w - 20), 85 - 1, c["accent"], c["accent2"], steps=40)
            draw_glyph(cv, key, w - 62, 43, 26, mix(c["bg"], c["accent2"], 0.55), width=4)
            cv.create_text(26, 34, text=title, anchor="w", fill=c["text"], font=self.f_title)
            cv.create_text(27, 62, text=line, anchor="w", fill=c["muted"], font=self.f_small, width=max(100, w - 160))
        cv.bind("<Configure>", draw)

    # ---------- page: check ----------

    def page_check(self):
        top = self.card(self.main)
        self.label(top, "Check a beat or melody", "h2").pack(anchor="w")
        self.label(top, "Pick a song file, a beat, a hum or a MIDI export from your DAW, or a whole folder of "
                        "them. You can also drop files on the app icon.", "small", wraplength=640).pack(anchor="w", pady=(4, 12))
        row = tk.Frame(top, bg=self.c["card"])
        row.pack(anchor="w")
        self.check_btn = FlatButton(row, "Choose a file...", self.pick_and_check, self)
        self.check_btn.pack(side="left")
        FlatButton(row, "Check a folder...", self.pick_and_check_folder, self, kind="secondary").pack(side="left", padx=(8, 0))
        FlatButton(row, "Record a melody...", self.open_recorder, self, kind="secondary").pack(side="left", padx=(8, 0))
        self.label(top, "WAV · MP3 · M4A · AIFF · FLAC · MIDI", "small").pack(anchor="w", pady=(8, 0))

        recent = [f for f in self.prefs.get("recent", []) if os.path.isfile(f)][:5]
        if recent:
            self.label(top, "Recent files", "small").pack(anchor="w", pady=(12, 2))
            for f in recent:
                link = tk.Label(top, text=os.path.basename(f), font=self.f_small, fg=self.c["accent2"], bg=self.c["card"],
                                cursor="hand2", anchor="w")
                link.pack(anchor="w")
                link.bind("<Button-1>", lambda e, f=f: self.start_check(f))

        from . import tips
        self.tip_step = getattr(self, "tip_step", 0)
        tipbox = self.card(self.main)
        trow = tk.Frame(tipbox, bg=self.c["card"])
        trow.pack(fill="x")
        self.label(trow, "TIP", "small", bg=self.c["card"]).pack(side="left", padx=(0, 10))
        self.tip_label = self.label(trow, tips.tip_for(time.time() // 86400, self.tip_step), "small", wraplength=560)
        self.tip_label.configure(fg=self.c["text"])
        self.tip_label.pack(side="left", fill="x", expand=True)
        FlatButton(trow, "Next tip", self.next_tip, self, kind="ghost").pack(side="right")

        self.results = self.card(self.main, expand=True)
        self.empty_state(self.results)

        search = self.card(self.main)
        row = tk.Frame(search, bg=self.c["card"])
        row.pack(fill="x")
        self.label(row, "Search the web for", "body").pack(side="left")
        self.entry(row, self.query).pack(side="left", fill="x", expand=True, padx=10, ipady=5)
        FlatButton(row, "Search", self.web_search, self).pack(side="left")
        FlatButton(row, "Engines...", self.search_settings, self, kind="secondary").pack(side="left", padx=(8, 0))

    def show_results(self, r, tracks=None, skipped=None):
        """Show a check result. `tracks` is [(track name, result)] when a whole Studio project was checked."""
        from .compare import verdict
        c = self.c
        for w in self.results.winfo_children():
            w.destroy()
        mel = [h for h in r["hits"] if h.kind == "melody"]
        beats = [h for h in r["hits"] if h.kind == "beat"]
        rhythms = [h for h in r["hits"] if h.kind == "rhythm"]
        worst = max((h.score for h in mel), default=0)
        head = tk.Frame(self.results, bg=c["card"])
        head.pack(fill="x")
        too_short = r.get("too_short")
        tk.Label(head, text="NOT ENOUGH TO CHECK" if too_short else verdict(worst).split(" - ")[0],
                 font=self.f_button, fg="#ffffff", bg=c["muted"] if too_short else severity_color(c, worst),
                 padx=12, pady=4).pack(side="left")
        if not too_short:
            gauge = tk.Canvas(head, width=130, height=88, bg=c["card"], highlightthickness=0, bd=0)
            gauge.pack(side="right", padx=(8, 0))
            draw_gauge(gauge, 65, 62, 52, worst, c)
            gauge.create_text(65, 78, text=f"{worst * 100:.0f}% alike", fill=c["muted"], font=self.f_caption)
        tempo = f" · about {r['tempo']:.0f} BPM" if r.get("tempo") else ""
        self.label(head, f"  {os.path.basename(r['file'])} · {len(r['notes'])} notes{tempo} · "
                         f"searched {r['library_size']} songs", "small").pack(side="left")
        if not too_short and " - " in verdict(worst):
            self.label(self.results, verdict(worst).split(" - ")[1].capitalize() + ".", "body").pack(anchor="w", pady=(10, 4))
        from .checker import explain
        self.last_result = r
        self.label(self.results, explain(r), "body", wraplength=700).pack(anchor="w", pady=(6, 8))
        if r.get("rhythm_index_missing"):
            self.label(self.results, "Tip: songs you added before version 0.16.0 are not in the new rhythm-only search yet. "
                       "Settings > Rebuild library index adds them (nothing is lost).", "small", wraplength=700).pack(anchor="w", pady=(0, 6))
        self._timeline(r, mel, rhythms)
        if tracks or skipped:
            from . import compare
            self.caption(self.results, "By track").pack(anchor="w", pady=(4, 2))
            for name, tr in tracks or []:
                tmel = [h for h in tr["hits"] if h.kind == "melody"]
                score = max((h.score for h in tmel), default=0)
                line = tk.Frame(self.results, bg=c["card"])
                line.pack(fill="x", pady=2)
                tk.Label(line, text=verdict(score).split(" - ")[0], font=self.f_caption, fg=c["on_accent"] if score < 0.8 else "#ffffff",
                         bg=severity_color(c, score), padx=8, pady=2, width=14).pack(side="left")
                self.label(line, f"  {name}", "body").pack(side="left")
                best = f"  closest: {tmel[0].title} ({tmel[0].score:.0%})" if tmel else "  nothing close in your library"
                self.label(line, best, "small").pack(side="left")
            if skipped:
                self.label(self.results, "Not checked on their own (fewer than %d notes, too short to compare): %s. "
                           "Add more notes to check them." % (compare.MIN_PHRASE, ", ".join(skipped)), "small", wraplength=700).pack(anchor="w", pady=(4, 0))
            self.caption(self.results, "Closest matches for the whole song").pack(anchor="w", pady=(10, 2))
        for h in mel[:6]:
            self._result_row(h)
        if rhythms:
            self.label(self.results, "Same rhythm, different notes (the long and short notes match; the melody does not):", "small").pack(anchor="w", pady=(12, 2))
            for h in rhythms[:3]:
                self._result_row(h)
        if beats:
            self.label(self.results, "Similar drum patterns (common in many songs, usually fine):", "small").pack(anchor="w", pady=(12, 2))
            for h in beats[:3]:
                self._result_row(h)
        tools = tk.Frame(self.results, bg=c["card"])
        tools.pack(fill="x", pady=(12, 0))
        if r["notes"]:
            FlatButton(tools, "Hear what FirstNote Studio heard", self.hear_result, self, kind="secondary").pack(side="left")
        FlatButton(tools, "Save report...", self.save_report, self, kind="secondary").pack(side="left", padx=8)
        if r.get("musipedia"):
            FlatButton(tools, "Also search Musipedia...", lambda: self.open_musipedia(r), self, kind="secondary").pack(side="left")
        self.label(self.results, "An early warning, not legal advice. It compares your melody with the open-licence songs in your library only.",
                   "small").pack(anchor="w", pady=(8, 0))
        if r.get("musipedia"):
            self.label(self.results, "\"Also search Musipedia\" opens their website in your browser. The shape of your first notes (up and down steps, "
                       "no sound) goes in the web address. Nothing is sent unless you click it.", "small", wraplength=700).pack(anchor="w", pady=(2, 0))

    def _timeline(self, r, mel, rhythms):
        """A strip showing your whole melody with the stretches that matched something marked in colour (where, not just how much)."""
        notes = r.get("notes") or []
        marks = [(h, "melody") for h in mel if h.score >= 0.4 and h.query_len][:4] + [(h, "rhythm") for h in rhythms if h.query_len][:2]
        if len(notes) < 2 or not marks:
            return
        c = self.c
        self.caption(self.results, "Where it matches in your melody").pack(anchor="w", pady=(4, 2))
        width, height = 700, 46
        cv = tk.Canvas(self.results, width=width, height=height + 16, bg=c["card"], highlightthickness=0)
        cv.pack(anchor="w")
        t0, t1 = notes[0].start, max(n.start + n.duration for n in notes)
        span = max(t1 - t0, 0.001)
        x_of = lambda t: 2 + (width - 4) * (t - t0) / span
        rounded(cv, 1, 1, width - 1, height - 1, 6, fill=c["entry"], outline=c["line"])
        lo, hi = min(n.pitch for n in notes), max(n.pitch for n in notes)
        for h, kind in marks:                                  # the matched stretches first, so the notes draw on top of them
            a = notes[min(h.query_start, len(notes) - 1)]
            b = notes[min(h.query_start + h.query_len, len(notes)) - 1]
            colour = severity_color(c, h.score) if kind == "melody" else c["accent2"]
            y0 = 3 if kind == "melody" else height - 9
            cv.create_rectangle(x_of(a.start), y0, max(x_of(b.start + b.duration), x_of(a.start) + 3), y0 + 6, fill=colour, outline="")
        for n in notes:
            y = 12 + (height - 24) * (1 - (n.pitch - lo) / max(hi - lo, 1))
            cv.create_line(x_of(n.start), y, max(x_of(n.start + n.duration), x_of(n.start) + 2), y, fill=c["muted"], width=2)
        beat = 60.0 / (r.get("tempo") or 120)
        bars, t = [], t0
        while t <= t1 and len(bars) < 200:
            bars.append(t)
            t += beat * 4
        for k, t in enumerate(bars[:60]):
            if k % max(1, len(bars) // 12) == 0:
                cv.create_text(x_of(t), height + 7, text=f"bar {k + 1}", fill=c["muted"], font=self.f_caption, anchor="w")
        self.label(self.results, "Top bar: melody matches (colour = how close). Bottom bar: same rhythm on other notes.", "small").pack(anchor="w", pady=(2, 6))

    def _result_row(self, h):
        c = self.c
        row = tk.Frame(self.results, bg=c["card"])
        row.pack(fill="x", pady=4)
        bar = tk.Canvas(row, width=120, height=10, bg=c["card"], highlightthickness=0)
        bar.pack(side="left", pady=6)
        fill = severity_color(c, h.score)

        def grow(step=1):                                     # the bar slides out to its length
            try:
                bar.delete("all")
                rounded(bar, 1, 1, max(8, 119 * h.score * min(1, step / 8)), 9, 4, fill=fill, outline=fill)
                if step < 8:
                    bar.after(25, grow, step + 1)
            except tk.TclError:
                pass                                          # the page changed meanwhile
        grow()
        tk.Label(row, text=f"{h.score:.0%}", width=5, font=self.f_button, bg=c["card"], fg=c["text"]).pack(side="left")
        text = tk.Frame(row, bg=c["card"])
        text.pack(side="left", fill="x", expand=True)
        self.label(text, h.title, "body").pack(anchor="w")
        self.label(text, h.detail, "small", wraplength=560).pack(anchor="w")
        if getattr(h, "relation", ""):
            self.label(text, h.relation, "small", wraplength=560).pack(anchor="w")
        if getattr(h, "hint", ""):
            tk.Label(text, text="To change it: " + h.hint, font=self.f_small, bg=c["card"], fg=c["accent"], justify="left", anchor="w",
                     wraplength=560).pack(anchor="w", pady=(2, 0))


    # ---------- recording (only when the user clicks Record) ----------

    def open_recorder(self):
        """Go to the Record page. The microphone stays closed until Record or Test the microphone is clicked."""
        self.show_page("record")

    def page_learn(self):
        from .learn_page import LearnView
        self.learn_view = LearnView(self, self.main)

    def page_record(self):
        from .record_page import RecordView
        self.record_view = RecordView(self, self.main)

    def rec_check(self, y=None):
        y = self.rec_samples if y is None else y
        self.close_recorder(keep=True)
        self.show_page("check")
        self.set_status("Listening to your recording...")
        self.background(self._check_samples, y)

    def _check_samples(self, y):
        from .checker import check_samples
        from .library import Library
        lib = Library(self.lib_path)
        try:
            r = check_samples(y, lib, "Your recording")
        finally:
            lib.close()
        self._finish_check(r)

    def close_recorder(self, keep=False):
        """Close the microphone (if open). The takes stay in memory until you delete them or close the app."""
        if self.recorder is not None:
            self.recorder.discard() if not keep else self.recorder.stop()
        self.rec_active = False
        self.rec_listening = False
        self.rec_mode = None
        self.root.title(f"FirstNote Studio {__version__}")
        self.draw_header()

    def catch_stop_signals(self):
        """Close politely when the system asks (kill, log out, Ctrl+C in a terminal) instead of ignoring it."""
        import signal
        self._stop_asked = False

        def asked(signum, frame):
            self._stop_asked = True

        def check():
            if self._stop_asked:
                self.quit_quietly()
            else:
                self.root.after(250, check)       # (also wakes Python up so it notices the signal)

        for name in ("SIGTERM", "SIGINT", "SIGHUP"):
            sig = getattr(signal, name, None)
            if sig is not None:
                try:
                    signal.signal(sig, asked)
                except (ValueError, OSError):
                    pass
        self.root.after(250, check)

    def remember_window(self):
        """Keep the window's size and place for next time (not while it is maximised or minimised, which would save odd numbers)."""
        from . import settings
        try:
            if self.root.state() != "normal":
                return
            self.prefs["window"] = f"{self.root.winfo_width()}x{self.root.winfo_height()}+{max(0, self.root.winfo_x())}+{max(0, self.root.winfo_y())}"
            settings.save(self.prefs)
        except (tk.TclError, OSError):
            pass

    def step_text_size(self, direction):
        """Ctrl and plus / Ctrl and minus: one step bigger or smaller writing."""
        order = list(TEXT_SIZES)
        now = order.index(self.prefs.get("text_size")) if self.prefs.get("text_size") in order else 0
        new = max(0, min(len(order) - 1, now + direction))
        if new == now:
            self.set_status("The writing is already as " + ("big" if direction > 0 else "small") + " as it goes.")
            return
        self.set_text_size(order[new])
        self.set_status(f"Text size: {order[new]}. (Ctrl and plus or minus changes it; Settings has the same choice.)")

    def quit_quietly(self):
        """Close without asking. A song with unsaved changes is kept in a 'recovered song' file in the data folder."""
        try:
            from . import studio
            if self.project is not None and getattr(self, "project_dirty", False) and not studio.is_empty(self.project):
                from .library import data_dir
                studio.save_project(self.project, os.path.join(data_dir(), "recovered-song.firstnote"))
        except Exception as e:
            log_problem(f"could not keep the unsaved song: {e}")
        self.remember_window()
        try:
            if self.studio is not None:
                self.studio.stop()
            self.close_recorder()
            self.root.destroy()
        except tk.TclError:
            pass

    def quit(self):
        try:
            self.root.after_cancel(self._anim_id)
        except (AttributeError, tk.TclError, ValueError):
            pass
        if self.studio is not None and self.project is not None and not self.studio.ok_to_leave("close FirstNote Studio"):
            return
        self.remember_window()
        if self.studio is not None:
            self.studio.stop()
        self.close_recorder()
        self.root.destroy()

    # ---------- page: studio ----------

    def page_studio(self):
        from .studio_page import StudioPage
        if self.studio is None:
            self.studio = StudioPage(self)
        self.studio.build()

    def _studio(self):
        from .studio_page import StudioPage
        if self.studio is None:
            self.studio = StudioPage(self)
        return self.studio

    def rec_to_studio(self, as_notes, y=None, name="Recording"):
        """Put a recording into the Studio, as an audio track or turned into notes."""
        y = self.rec_samples if y is None else y
        self.close_recorder(keep=True)
        st = self._studio()
        if as_notes:
            self.set_status("Listening to your recording...")
            self.background(self._hum_to_notes, y)
            return
        st.edit()
        from . import studio
        if studio.add_track(self.project, "audio", name, y) is None:
            self.studio_undo.pop()
            messagebox.showinfo("FirstNote Studio", f"A song can have up to {studio.MAX_TRACKS} tracks. Remove one first.")
            return
        self.studio_selected = len(self.project.tracks) - 1
        self.show_page("studio")
        self.set_status("Your recording is now a track in FirstNote Studio. It stays on this computer.")

    def audio_track_to_notes(self, track):
        self.set_status("Listening to your recording...")
        self.background(self._hum_to_notes, track.audio, track.name)

    def _hum_to_notes(self, y, name="Hummed melody"):
        from . import studio
        from .analyze import extract_melody
        st = self._studio()
        heard = extract_melody(y, studio.SR)

        def done():
            if len(heard) < 2:
                self.show_page("studio")
                messagebox.showinfo("Turn into notes", "No clear melody was heard. Try a louder, steadier hum or whistle.")
                return
            shift = heard[0].start
            from .notes import Note
            heard2 = [Note(n.pitch, n.start - shift, n.duration) for n in heard]
            span = heard2[-1].start + heard2[-1].duration
            bars = next((b for b in studio.BAR_CHOICES if b * 16 * self.project.step_seconds >= span), studio.BAR_CHOICES[-1])
            st.edit()
            if bars > self.project.bars:
                studio.set_bars(self.project, bars)
            t = studio.add_track(self.project, "melody", "Hummed melody")
            if t is None:
                self.studio_undo.pop()
                messagebox.showinfo("FirstNote Studio", f"A song can have up to {studio.MAX_TRACKS} tracks. Remove one first.")
                return
            t.notes = studio.quantize_notes(heard2, self.project.bpm, self.project.bars)
            self.studio_selected = len(self.project.tracks) - 1
            self.studio_page_start = 0
            self.show_page("studio")
            self.set_status(f"Turned what you hummed into {len(t.notes)} notes. Change anything that isn't right.")
        self.ui(done)

    # ---------- page: write notes ----------

    def page_write(self):
        from . import write_page
        write_page.build(self)

    def scale_pitches(self):
        """The pitch classes (0-11) of the chosen scale lock, or None when the lock is off."""
        from . import vocal
        name = self.write_scale.get()
        if name == "Off" or name not in vocal.SCALE_NOTES:
            return None
        keys = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        root = keys.index(self.write_key.get()) if self.write_key.get() in keys else 0
        return {(root + st) % 12 for st in vocal.SCALE_NOTES[name]}

    def snap_to_scale(self, pitch):
        """The nearest pitch inside the scale lock (the same one when the lock is off or already inside)."""
        allowed = self.scale_pitches()
        if allowed is None or pitch % 12 in allowed:
            return pitch
        for d in (1, 2, 3):
            for cand in (pitch - d, pitch + d):
                if cand % 12 in allowed:
                    return cand
        return pitch

    def draw_piano(self):
        cv, c = self.piano, self.c
        if not cv.winfo_exists() or self.page_name != "write":      # a delayed redraw can arrive after you left the page
            return
        cv.delete("all")
        from .gui import mix as _mix
        allowed = self.scale_pitches()
        chord = self.write_chord.get()
        self.octave_label.config(text=("Click a key to add a " + chord + " chord on it. " if chord != "off" else "Click a key to add it. ")
                                 + f"Showing C{self.octave} to B{self.octave + 1}.")
        w = cv.winfo_width()
        whites = [0, 2, 4, 5, 7, 9, 11]
        kw = w / 14
        for i in range(14):
            pitch = 12 * (self.octave + 1) + 12 * (i // 7) + whites[i % 7]
            out = allowed is not None and pitch % 12 not in allowed
            cv.create_rectangle(i * kw + 1, 0, (i + 1) * kw - 1, 102, fill=_mix(c["key_white"], c["bg"], 0.6) if out else c["key_white"],
                                outline=c["line"], tags=("key", f"p{pitch}"))
            if allowed is not None and not out:
                cv.create_oval(i * kw + kw / 2 - 3, 74, i * kw + kw / 2 + 3, 80, fill=c["accent"], outline="")
            if i % 7 == 0:
                cv.create_text(i * kw + kw / 2, 92, text=f"C{self.octave + i // 7}", fill="#8a90a0", font=self.f_small)
        for i in range(14):
            if i % 7 in (0, 1, 3, 4, 5):
                pitch = 12 * (self.octave + 1) + 12 * (i // 7) + whites[i % 7] + 1
                x = (i + 1) * kw
                out = allowed is not None and pitch % 12 not in allowed
                cv.create_rectangle(x - kw * 0.3, 0, x + kw * 0.3, 62, fill=_mix(c["key_black"], c["bg"], 0.5) if out else c["key_black"],
                                    outline=c["key_black"], tags=("key", f"p{pitch}"))
        cv.tag_bind("key", "<Button-1>", self.piano_click)

    def piano_click(self, event):
        item = self.piano.find_withtag("current")
        tags = self.piano.gettags(item[0]) if item else ()
        pitch = next((int(t[1:]) for t in tags if t.startswith("p")), None)
        if pitch is not None:
            self.press_pitch(pitch)

    def press_pitch(self, pitch):
        """Add a note (or a chord) from the piano, clicked or typed on the computer keyboard, and play it in the part's sound."""
        from . import notation
        pitch = self.snap_to_scale(pitch)
        part = self.write_parts[self.write_active]
        if part.kind != "notes":
            return
        chord = self.write_chord.get()
        length = self.note_len.get()
        if chord == "off":
            pitches = [pitch]
            self.add_token(notation.note_name(pitch))
        else:
            pitches = [pitch + i for i in notation.CHORDS[chord] if pitch + i <= 127]
            self.redo_stack.clear()
            self.melody_text.set((self.melody_text.get().rstrip() + " " + notation.chord_token(pitch, chord, length)).strip())
        self.flash_key(pitch)
        try:
            import numpy as np
            from . import studio
            y = np.zeros(int(0.9 * studio.SR), np.float32)
            for q in pitches:
                snd = studio.synth_note(q, 0.6, part.sound, tune=part.tune)
                m = min(len(snd), len(y))
                y[:m] += (0.5 / max(1, len(pitches)) ** 0.5) * snd[:m]
            notation.play_samples(y, "firstnote_note.wav")
        except Exception:
            pass  # sound is a nice extra; never block note entry

    def flash_key(self, pitch):
        for item in self.piano.find_withtag(f"p{pitch}"):
            self.piano.itemconfig(item, fill=self.c["accent"])
        self.root.after(150, self.draw_piano)

    # Computer keyboard as a piano: the home row is the white keys, the row above is the black keys.
    KEY_PITCHES = {"a": 0, "w": 1, "s": 2, "e": 3, "d": 4, "f": 5, "t": 6, "g": 7, "y": 8, "h": 9, "u": 10, "j": 11,
                   "k": 12, "o": 13, "l": 14}

    def _on_key(self, event):
        if self.page_name != "write" or not getattr(self, "piano", None):
            return
        if isinstance(self.root.focus_get(), (tk.Entry, tk.Text)) or event.state & 0x4:
            return                     # typing in a box, or a shortcut like Ctrl+C
        offset = self.KEY_PITCHES.get((event.char or "").lower())
        if offset is not None:
            self.press_pitch(12 * (self.octave + 1) + offset)

    def update_summary(self):
        from .notation import NotationError, describe_melody
        try:
            bpm = float(self.bpm.get())
            text = describe_melody(self.melody_text.get(), bpm if 20 <= bpm <= 400 else 120)
            color = self.c["muted"]
        except NotationError as e:
            text, color = str(e), self.c["bad"]
        except ValueError:
            text, color = "Tempo must be a number between 20 and 400.", self.c["bad"]
        try:
            self.summary.config(text=text, fg=color)
        except tk.TclError:
            pass                       # the page was closed

    def add_token(self, name):
        length = self.note_len.get()
        token = name if length == "1" else f"{name}:{length}"
        self.redo_stack.clear()
        self.melody_text.set((self.melody_text.get().rstrip() + " " + token).strip())

    def undo_note(self):
        if not self.melody_text.get().strip() and getattr(self, "cleared", ""):
            self.melody_text.set(self.cleared)          # bring back what Clear removed
            self.cleared = ""
            return
        parts = self.melody_text.get().split()
        while parts and parts[-1] == "|":
            parts.pop()
        if parts:
            self.redo_stack.append(parts[-1])
        self.melody_text.set(" ".join(parts[:-1]))

    def redo_note(self):
        if self.redo_stack:
            self.melody_text.set((self.melody_text.get().rstrip() + " " + self.redo_stack.pop()).strip())

    def clear_notes(self):
        if self.melody_text.get().strip():
            self.redo_stack.clear()
            self.cleared = self.melody_text.get()
            self.melody_text.set("")
            self.set_status("Cleared. Click Undo to bring it back.")

    def transpose(self, semitones):
        from .notation import NotationError, transpose_text
        try:
            self.melody_text.set(transpose_text(self.melody_text.get(), semitones))
        except NotationError as e:
            messagebox.showinfo("Move notes", str(e))

    def tap_tempo(self):
        import time
        from .notation import tap_tempo
        now = time.time()
        if self.taps and now - self.taps[-1] > 3:
            self.taps = []
        self.taps.append(now)
        bpm = tap_tempo([t - self.taps[0] for t in self.taps])
        if bpm:
            self.bpm.set(str(int(bpm)))
        self.set_status("Tap the Tap button along with your beat. Four or more taps work best.")

    def shift_octave(self, d):
        self.octave = max(1, min(6, self.octave + d))
        self.draw_piano()

    def typed(self):
        """Return (notes, bpm, beat) for the melody being written (the open notes part, else the first one), or None after showing the problem."""
        from . import write_page
        from .notation import NotationError, parse_melody
        try:
            bpm = float(self.bpm.get())
            if not 20 <= bpm <= 400:
                raise ValueError
        except ValueError:
            messagebox.showerror("Tempo", "Tempo must be a number between 20 and 400.")
            return None
        part = self.write_parts[self.write_active]
        if part.kind != "notes":
            part = write_page.lead(self.write_parts) or next((p for p in self.write_parts if p.kind == "notes"), None)
        try:
            notes = parse_melody(part.text if part else "", bpm)
        except NotationError as e:
            messagebox.showerror("Notes", str(e))
            return None
        return notes, bpm, write_page.beat_of(self.write_parts)

    def check_typed(self):
        t = self.typed()
        if not t:
            return
        notes, bpm, beat = t
        if len(notes) < 5:
            messagebox.showinfo("Check", "Add at least 5 notes so there is a phrase to compare.")
            return
        self.show_page("check")
        self.set_status("Comparing your melody with the library...")
        self.background(self._check_notes, notes, bpm, beat)

    def _check_notes(self, notes, bpm, beat, label="Your written melody"):
        from .checker import check_notes
        from .library import Library
        lib = Library(self.lib_path)
        try:
            r = check_notes(notes, beat, bpm, lib, label)
        finally:
            lib.close()
        self._finish_check(r)

    def play_typed(self):
        """Play the whole piece (every part, in its own sound)."""
        from . import write_page
        from .notation import play_samples
        p = write_page.make_project(self)
        if p is None:
            return
        if all(not t.notes and not any(any(r) for r in t.pattern.values()) for t in p.tracks):
            messagebox.showinfo("Play", "Write some notes first.")
            return
        from . import studio
        self.set_status("Playing your piece...")
        play_samples(studio.render_stereo(p))

    def save_midi(self):
        from . import write_page
        p = write_page.make_project(self)
        if not p:
            return
        path = filedialog.asksaveasfilename(defaultextension=".mid", filetypes=[("MIDI file", "*.mid")],
                                            initialfile="my piece.mid")
        if path:
            from . import studio
            studio.to_midi(p, path)
            self.set_status(f"Saved {os.path.basename(path)}. Drag it into your DAW (GarageBand, Logic, FL Studio, BandLab...).")

    def save_wav(self):
        from . import write_page
        p = write_page.make_project(self)
        if not p:
            return
        path = filedialog.asksaveasfilename(defaultextension=".wav", filetypes=[("WAV audio", "*.wav")],
                                            initialfile="my piece.wav")
        if path:
            from . import studio
            studio.export_wav(p, path, loudness=self.wav_loudness())
            self.set_status(f"Saved {os.path.basename(path)}.")

    def load_midi(self):
        path = filedialog.askopenfilename(filetypes=[("MIDI file", "*.mid *.midi")])
        if path:
            self._load_midi_into_editor(path)

    def _load_midi_into_editor(self, path):
        from . import write_page
        write_page.load_midi_parts(self, path)

    # ---------- page: library ----------

    def page_library(self):
        from . import sources
        from .library import Library
        c = self.c
        lib = Library(self.lib_path)
        n, mb = lib.count(), lib.size_mb()
        states = {s.id: lib.source_state(s.id) for s in sources.SOURCES}
        lib.close()

        top = self.card(self.main)
        row = tk.Frame(top, bg=c["card"])
        row.pack(fill="x")
        self.label(row, "Songs you can compare with", "h2").pack(side="left")
        self.label(row, f"   {n:,} songs · {mb:.1f} MB on disk", "small").pack(side="left")
        tiles = tk.Frame(top, bg=c["card"])
        tiles.pack(fill="x", pady=(10, 0))
        self.stat_tile(tiles, f"{n:,}", "songs in your library").pack(side="left")
        self.stat_tile(tiles, f"{mb:.1f} MB", "kept on disk").pack(side="left", padx=10)
        self.stat_tile(tiles, str(len(sources.SOURCES)), "free song sources").pack(side="left")
        find = tk.Frame(top, bg=c["card"])
        find.pack(fill="x", pady=(12, 0))
        self.find_text = tk.StringVar()
        e = self.entry(find, self.find_text)
        e.pack(side="left", fill="x", expand=True, ipady=5)
        e.bind("<Return>", lambda ev: self.find_in_library())
        FlatButton(find, "Library search", self.find_in_library, self).pack(side="left", padx=(8, 0))
        self.find_results = tk.Label(top, text="Type a song, artist or composer to see if it's in your library.",
                                     font=self.f_small, bg=c["card"], fg=c["muted"], justify="left", anchor="w")
        self.find_results.pack(fill="x", pady=(8, 0))

        box = self.card(self.main)
        self.label(box, "Free song sources", "body").pack(anchor="w")
        self.label(box, "Only sources with free, open licenses. Tick the ones you want, then click Add. "
                        "Only small fingerprints are kept.", "small", wraplength=700).pack(anchor="w", pady=(2, 8))
        self.source_vars = {}
        for src in sources.SOURCES:
            st = states[src.id]
            var = tk.BooleanVar(value=False)
            self.source_vars[src.id] = var
            r = tk.Frame(box, bg=c["card"])
            r.pack(fill="x", pady=3)
            tk.Checkbutton(r, variable=var, bg=c["card"], activebackground=c["card"], selectcolor=c["card2"],
                           highlightthickness=0).pack(side="left", anchor="n")
            text = tk.Frame(r, bg=c["card"])
            text.pack(side="left", fill="x", expand=True)
            self.label(text, f"{src.name}  ·  {src.license}", "body").pack(anchor="w")
            self.label(text, f"{src.blurb} {src.size}.", "small", wraplength=640).pack(anchor="w")
            if st:
                when = time.strftime("%b %d", time.localtime(st[1]))
                status = f"Added: {st[0]:,} songs, updated {when}" + (" (unfinished: click Add to continue)"
                                                                      if st[2] == "partial" else "")
                self.label(text, status, "small").pack(anchor="w")
                FlatButton(r, "Remove", lambda i=src.id: self.remove_source(i), self, kind="secondary").pack(side="right")
        buttons = tk.Frame(box, bg=c["card"])
        buttons.pack(fill="x", pady=(10, 0))
        self.add_btn = FlatButton(buttons, "Add selected", self.add_selected, self)
        self.add_btn.pack(side="left")
        FlatButton(buttons, "Update library", self.update_library, self, kind="secondary").pack(side="left", padx=8)
        self.cancel_btn = FlatButton(buttons, "Stop", self.cancel_work, self, kind="secondary")
        self.weekly = tk.BooleanVar(value=self.prefs["update_library_weekly"])
        tk.Checkbutton(box, text="Look for new songs about once a week (uses the internet)", variable=self.weekly,
                       command=self.toggle_weekly, font=self.f_small, bg=c["card"], fg=c["text"],
                       selectcolor=c["card2"], activebackground=c["card"], activeforeground=c["text"],
                       highlightthickness=0).pack(anchor="w", pady=(10, 0))

        own = self.card(self.main)
        self.label(own, "Your own songs", "body").pack(anchor="w")
        self.label(own, "Add a folder of MIDI or audio files, like your past releases or reference tracks. "
                        "The files stay where they are.", "small", wraplength=700).pack(anchor="w", pady=(2, 8))
        FlatButton(own, "Add a folder...", self.add_folder, self, kind="secondary").pack(anchor="w")

    def find_in_library(self):
        from .library import Library
        lib = Library(self.lib_path)
        try:
            rows = lib.find_titles(self.find_text.get(), limit=12)
        finally:
            lib.close()
        names = {s.id: s.name for s in __import__("firstnote.sources", fromlist=["x"]).SOURCES}
        if not self.find_text.get().strip():
            text = "Type a song, artist or composer first."
        elif not rows:
            text = "Nothing in your library matches that."
        else:
            text = "\n".join(f"{t}   ({names.get(src, src)})" for t, src in rows)
        self.find_results.config(text=text, fg=self.c["text"] if rows else self.c["muted"])

    def toggle_weekly(self):
        from . import settings
        self.prefs["update_library_weekly"] = self.weekly.get()
        settings.save(self.prefs)

    def add_selected(self):
        picked = [i for i, v in self.source_vars.items() if v.get()]
        if not picked:
            messagebox.showinfo("Song library", "Tick at least one source first.")
            return
        if not messagebox.askyesno("Add songs", "This uses the internet and may take a while. The downloads are "
                                   "deleted afterwards and only small fingerprints are kept. Continue?"):
            return
        self.run_library_job(lambda lib, prog, cancel: self._install_many(picked, lib, prog, cancel))

    def update_library(self):
        from . import sources
        self.run_library_job(lambda lib, prog, cancel: sources.update_all(lib, prog, cancel))

    def _install_many(self, ids, lib, prog, cancel):
        from . import sources
        total, problems = 0, []
        for i in ids:
            added, failed = sources.install(i, lib, prog, cancel)
            total += added
            problems += failed
        return total, problems

    def run_library_job(self, job):
        """Run a library download/update in the background, with a Stop button."""
        if getattr(self, "job_running", False):
            return
        self.job_running = True
        self.cancel = threading.Event()
        self.cancel_btn.pack(side="left")
        self.add_btn.config(state="disabled")

        def work():
            from .library import Library
            lib = Library(self.lib_path)
            def prog(done, total, name):
                self.set_progress(done, total)
                self.set_status(f"{os.path.basename(str(name))}: {done:,}" + (f" of {total:,}" if total else ""))
            try:
                added, failed = job(lib, prog, self.cancel.is_set)
                msg = f"Added {added:,} new songs." + (f" {len(failed)} files couldn't be read." if failed else "")
                self.set_status("Stopped. " + msg if self.cancel.is_set() else "Done. " + msg)
            finally:
                lib.close()
                self.job_running = False
                self.ui(lambda: self.page_name == "library" and self.show_page("library"))
        self.background(work)

    def cancel_work(self):
        if getattr(self, "cancel", None):
            self.cancel.set()
            self.set_status("Stopping...")

    def remove_source(self, source_id):
        from .library import Library
        if messagebox.askyesno("Remove songs", "Remove these songs from your library? You can add them again later."):
            lib = Library(self.lib_path)
            lib.remove_source(source_id)
            lib.close()
            self.show_page("library")

    def add_folder(self):
        folder = filedialog.askdirectory(title="Pick a folder of songs")
        if folder:
            self.background(self._index, folder)

    def _index(self, folder):
        from .library import Library
        lib = Library(self.lib_path)
        def prog(done, total, f):
            self.set_progress(done, total)
            self.set_status(f"Adding {done}/{total}: {os.path.basename(f)}")
        added, failed = lib.add_folder(folder, progress=prog)
        lib.compact()
        lib.close()
        self.set_status(f"Added {added} files" + (f", {len(failed)} could not be read." if failed else "."))
        self.ui(lambda: self.page_name == "library" and self.show_page("library"))

    # ---------- page: settings ----------

    def page_settings(self):
        c = self.c
        look = self.card(self.main)
        self.label(look, "Appearance", "body").pack(anchor="w")
        row = tk.Frame(look, bg=c["card"])
        row.pack(anchor="w", pady=(8, 0))
        FlatButton(row, "Dark", lambda: self.set_theme("dark"), self,
                   kind="primary" if self.prefs.get("theme", "dark") == "dark" else "secondary").pack(side="left")
        FlatButton(row, "Studio grey", lambda: self.set_theme("studio"), self,
                   kind="primary" if self.prefs.get("theme") == "studio" else "secondary").pack(side="left", padx=8)
        FlatButton(row, "Midnight", lambda: self.set_theme("midnight"), self,
                   kind="primary" if self.prefs.get("theme") == "midnight" else "secondary").pack(side="left")
        FlatButton(row, "Light", lambda: self.set_theme("light"), self,
                   kind="primary" if self.prefs.get("theme") == "light" else "secondary").pack(side="left", padx=(8, 0))
        more = (("Forest", "forest"), ("Dusk", "dusk"), ("Sand", "sand"), ("Ocean", "ocean"), ("Rose", "rose"), ("Mint", "mint"), ("Sky", "sky"), ("Peach", "peach"), ("Lavender", "lavender"), ("Copper", "copper"), ("Slate", "slate"), ("Sage", "sage"), ("Plum", "plum"), ("Ember", "ember"), ("Iris", "iris"), ("Linen", "linen"), ("Tide", "tide"), ("Dawn", "dawn"), ("Storm", "storm"), ("Cedar", "cedar"), ("Honey", "honey"), ("Aurora", "aurora"), ("Opal", "opal"), ("Mocha", "mocha"), ("Glacier", "glacier"), ("Moss", "moss"), ("Coral", "coral"), ("Ink", "ink"), ("Neon", "neon"), ("Paper", "paper"), ("Carbon", "carbon"), ("Lagoon", "lagoon"), ("High contrast", "contrast"))
        for first in range(0, len(more), 4):                          # four looks to a row, so the page never gets wider than the window
            rowx = tk.Frame(look, bg=c["card"])
            rowx.pack(anchor="w", pady=(8, 0))
            for k, (label, key) in enumerate(more[first:first + 4]):
                FlatButton(rowx, label, lambda key=key: self.set_theme(key), self,
                           kind="primary" if self.prefs.get("theme") == key else "secondary").pack(side="left", padx=(0 if k == 0 else 8, 0))
        self.label(look, "Colours (these also colour the app icon, the header and the Dock or taskbar icon while "
                         "FirstNote Studio is open)", "small", wraplength=640).pack(anchor="w", pady=(14, 6))
        from . import settings
        samples = [(name, label, a1, a2) for name, (label, a1, a2) in settings.PALETTES.items()]
        samples.insert(0, ("look", "From the look", *accent_pair({**self.prefs, "palette_pick": False, "palette": "signal"})[:2]))
        samples.append(("custom", "Custom", *settings.palette_colors({**self.prefs, "palette": "custom"})))
        for start in range(0, len(samples), 5):               # five to a row so the page never gets wider than the window
            swatches = tk.Frame(look, bg=c["card"])
            swatches.pack(anchor="w", pady=(0, 6))
            for name, label, a1, a2 in samples[start:start + 5]:
                self._swatch(swatches, name, label, a1, a2)
        row2 = tk.Frame(look, bg=c["card"])
        row2.pack(anchor="w", pady=(10, 0))
        FlatButton(row2, "Pick my own colours...", self.pick_custom_colors, self, kind="secondary").pack(side="left")
        self.label(look, "The file icon of the app itself (in Finder, Explorer or the pinned taskbar icon) keeps the "
                         "original colours; your colours show on the window, in the Dock or taskbar while the app runs, "
                         "and in the header.", "small", wraplength=640).pack(anchor="w", pady=(8, 0))

        search = self.card(self.main)
        self.label(search, "Web search", "body").pack(anchor="w")
        self.label(search, "Choose one or more search engines and the browser that opens them.", "small", wraplength=640).pack(anchor="w", pady=(2, 8))
        FlatButton(search, "Search engines...", self.search_settings, self, kind="secondary").pack(anchor="w")

        comfort = self.card(self.main)
        self.label(comfort, "Comfort", "body").pack(anchor="w")
        self.label(comfort, "Bigger writing is easier to read; on a small screen the largest size may need a bigger window. "
                            "A calm header keeps the wave at the top still.", "small", wraplength=640).pack(anchor="w", pady=(2, 8))
        self.text_choice = tk.StringVar(value=self.prefs.get("text_size", "normal") if self.prefs.get("text_size") in TEXT_SIZES else "normal")
        self.segment(comfort, [("normal", "Normal text"), ("large", "Large text"), ("xlarge", "Extra large text")],
                     self.text_choice, lambda *_: self.set_text_size(self.text_choice.get())).pack(anchor="w")
        self.calm_var = tk.BooleanVar(value=bool(self.prefs.get("calm_header")))
        tk.Checkbutton(comfort, text="Keep the header still (no moving wave)", variable=self.calm_var, command=self.toggle_calm_header,
                       font=self.f_small, bg=c["card"], fg=c["text"], selectcolor=c["card2"], activebackground=c["card"],
                       activeforeground=c["text"], highlightthickness=0).pack(anchor="w", pady=(8, 0))
        self.clock_var = tk.BooleanVar(value=bool(self.prefs.get("follow_clock")))
        tk.Checkbutton(comfort, text="Light look by day, dark look at night (follows the clock)", variable=self.clock_var, command=self.toggle_follow_clock,
                       font=self.f_small, bg=c["card"], fg=c["text"], selectcolor=c["card2"], activebackground=c["card"],
                       activeforeground=c["text"], highlightthickness=0).pack(anchor="w", pady=(2, 0))
        self.label(comfort, "How much room the cards have", "small").pack(anchor="w", pady=(10, 4))
        self.density_choice = tk.StringVar(value=self.prefs.get("density", "normal") if self.prefs.get("density") in DENSITIES else "normal")
        self.segment(comfort, [("snug", "Snug"), ("normal", "Normal"), ("roomy", "Roomy")],
                     self.density_choice, lambda *_: self.set_density(self.density_choice.get())).pack(anchor="w")
        crow = tk.Frame(comfort, bg=c["card"])
        crow.pack(anchor="w", pady=(8, 0))
        FlatButton(crow, "Surprise me with a look", self.surprise_look, self, kind="secondary").pack(side="left")
        FlatButton(crow, "Slim or wide side rail", self.toggle_slim_rail, self, kind="secondary").pack(side="left", padx=8)
        FlatButton(crow, "Recent messages", self.show_messages, self, kind="secondary").pack(side="left")
        FlatButton(crow, "Shortcuts", self.show_shortcuts, self, kind="secondary").pack(side="left", padx=8)

        saving = self.card(self.main)
        self.label(saving, "Saving", "body").pack(anchor="w")
        self.label(saving, "While a Studio song has unsaved changes, a copy is kept on this computer so a crash does not lose your work "
                           "(the Recent button in the Studio offers it back).", "small", wraplength=640).pack(anchor="w", pady=(2, 8))
        self.autosave_choice = tk.StringVar(value=str(int(self.prefs.get("autosave_seconds", 45))))
        self.segment(saving, [("0", "Off"), ("30", "Every 30 seconds"), ("45", "Every 45 seconds"), ("120", "Every 2 minutes")],
                     self.autosave_choice, lambda *_: self.set_autosave(int(self.autosave_choice.get()))).pack(anchor="w")

        wavs = self.card(self.main)
        self.label(wavs, "Saving WAV files", "body").pack(anchor="w")
        self.label(wavs, "How loud a song is when you save it as a WAV file. Streaming sites turn loud songs down to about -14 dB, so that choice "
                         "is the safest for sharing; Loud is for songs you want to stand out. Peaks are rounded off smoothly, never cut flat.",
                   "small", wraplength=640).pack(anchor="w", pady=(2, 8))
        self.wav_choice = tk.StringVar(value=str(self.prefs.get("wav_loudness", "peak")))
        self.segment(wavs, [("peak", "Just under full"), ("streaming", "Streaming (-14 dB)"), ("loud", "Loud (-9 dB)")],
                     self.wav_choice, lambda *_: self.set_wav_loudness(self.wav_choice.get())).pack(anchor="w")

        upd = self.card(self.main)
        self.label(upd, "Updates and health", "body").pack(anchor="w")
        self.auto_update = tk.BooleanVar(value=self.prefs["check_updates_on_start"])
        tk.Checkbutton(upd, text="Check for updates when the app starts (uses the internet)", variable=self.auto_update,
                       command=self.toggle_auto_update, font=self.f_small, bg=c["card"], fg=c["text"],
                       selectcolor=c["card2"], activebackground=c["card"], activeforeground=c["text"],
                       highlightthickness=0).pack(anchor="w", pady=(4, 8))
        row = tk.Frame(upd, bg=c["card"])
        row.pack(anchor="w")
        FlatButton(row, "Check for updates / Update now", self.check_updates, self, kind="secondary").pack(side="left")
        FlatButton(row, "Run self-check", self.selfcheck, self, kind="secondary").pack(side="left", padx=8)
        self.health = self.label(upd, "", "small")
        self.health.pack(anchor="w", pady=(8, 0))

        from . import license_page
        license_page.add_card(self)                # shows nothing until purchase keys are switched on (1.0)

        fix = self.card(self.main)
        self.label(fix, "Repair", "body").pack(anchor="w")
        self.label(fix, "Something odd? You shouldn't need to uninstall. Repair checks FirstNote Studio's own files and fixes "
                        "what is damaged. Your songs and your own files are never deleted.", "small",
                   wraplength=640).pack(anchor="w", pady=(2, 8))
        row = tk.Frame(fix, bg=c["card"])
        row.pack(anchor="w")
        FlatButton(row, "Repair now", self.repair_now, self, kind="secondary").pack(side="left")
        FlatButton(row, "Rebuild library index", self.rebuild_library, self, kind="secondary").pack(side="left", padx=8)
        FlatButton(row, "Reset settings", self.reset_settings, self, kind="secondary").pack(side="left")
        self.label(fix, f"Your data lives in its own folder, apart from the app, so updates and reinstalls keep it:\n"
                        f"{data_dir()}", "small", wraplength=640).pack(anchor="w", pady=(8, 0))

        about = self.card(self.main)
        self.label(about, f"FirstNote Studio {__version__} · Copyright (c) 2026 Jamir Alexander Mack · PolyForm Strict license (no selling, sharing or forks)", "small", wraplength=640).pack(anchor="w")
        self.label(about, "Your music is analysed on this computer and never uploaded. The app only goes online "
                          "when you click Download, Search or Check for updates.", "small", wraplength=640).pack(anchor="w", pady=(4, 0))

    def repair_now(self):
        from . import repair
        self.set_status("Checking FirstNote Studio's own files...")
        self.background(self._repair)

    def _repair(self):
        from . import repair
        lines = repair.repair()
        text = "\n".join(lines) if lines else "Everything checked out. Nothing needed repairing."
        self.set_status("Repair finished.")
        self.ui(lambda: messagebox.showinfo("Repair", text))

    def rebuild_library(self):
        def work():
            from .library import Library
            lib = Library(self.lib_path)
            try:
                n = lib.rebuild_index()
            finally:
                lib.close()
            self.set_status("Search index rebuilt.")
            self.ui(lambda: messagebox.showinfo("Library", f"Rebuilt the search index for {n} songs. Your songs were not changed."))
        self.set_status("Rebuilding the search index...")
        self.background(work)

    def reset_settings(self):
        from . import repair, settings
        if messagebox.askyesno("Reset settings", "Put all settings back to their defaults? "
                                                 "Your song library and history are not touched."):
            msg = repair.reset_settings()
            self.prefs = settings.load()
            self.c = make_colors(self.prefs)
            self.build()
            self.set_status(msg)

    def _swatch(self, parent, name, label, a1, a2):
        """A small rounded colour sample you can click; the chosen one has a ring round it."""
        c = self.c
        cell = tk.Frame(parent, bg=c["card"])
        cell.pack(side="left", padx=(0, 10))
        cv = tk.Canvas(cell, width=64, height=44, bg=c["card"], highlightthickness=0, cursor="hand2")
        cv.pack()
        if name == "look":
            chosen = not self.prefs.get("palette_pick") and self.prefs.get("palette") != "custom"
        else:
            chosen = bool(self.prefs.get("palette_pick")) and self.prefs.get("palette") == name or (name == "custom" and self.prefs.get("palette") == "custom")
        rounded(cv, 2, 2, 62, 42, 12, fill=c["text"] if chosen else c["card"], outline=c["text"] if chosen else c["line"])
        for i in range(8):                                    # a two-colour gradient inside the ring
            cv.create_rectangle(6 + i * 6.5, 7, 12.5 + i * 6.5, 37, fill=mix(a1, a2, i / 7), outline="")
        cv.bind("<Button-1>", lambda e: self.set_palette(name))
        self.label(cell, label, "small").pack()

    def set_palette(self, name):
        from . import settings
        if name == "look":
            self.prefs["palette_pick"], self.prefs["palette"] = False, "signal"
        else:
            self.prefs["palette_pick"], self.prefs["palette"] = True, name
        settings.save(self.prefs)
        self.c = make_colors(self.prefs)
        self.build()
        self.refresh_icon()

    def pick_custom_colors(self):
        from tkinter import colorchooser
        from . import settings
        first = colorchooser.askcolor(color=self.prefs.get("custom_accent"), title="Pick the main colour")[1]
        if not first:
            return
        second = colorchooser.askcolor(color=self.prefs.get("custom_accent2"), title="Pick the second colour")[1]
        if second:
            self.prefs.update(custom_accent=first, custom_accent2=second)
            self.set_palette("custom")

    def set_theme(self, name):
        from . import settings
        self.prefs["theme"] = name
        settings.save(self.prefs)
        self.c = make_colors(self.prefs)
        self.build()
        self.refresh_icon()

    # ---------- helpers ----------

    def ui(self, fn):
        """Run fn on the window's own thread. Background work must use this."""
        self._ui_queue.put(fn)

    def _drain_ui_queue(self):
        while True:
            try:
                fn = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            fn()
        self.root.after(50, self._drain_ui_queue)

    def show_error(self, kind, value, tb):
        """A bug in a button or key handler: save the details, tell the user kindly, keep the app running.
        The box has a button that copies the details so they are easy to paste into a bug report."""
        details = error_details(kind, value, tb)
        path = log_problem(details)
        self.error_count = getattr(self, "error_count", 0) + 1
        box = getattr(self, "error_box", None)
        if box is not None and box.winfo_exists():           # one box at a time, however many errors follow
            self.error_more.config(text=f"{self.error_count - 1} more error(s) since this box opened.")
            return
        c = self.c
        win = self.error_box = tk.Toplevel(self.root, bg=c["bg"])
        win.title("FirstNote Studio hit a problem")
        win.transient(self.root)
        body = tk.Frame(win, bg=c["card"], padx=22, pady=18)
        body.pack(fill="both", expand=True, padx=12, pady=12)
        self.label(body, "Sorry, something went wrong", "h2").pack(anchor="w")
        self.label(body, str(value)[:300] or kind.__name__, "body", wraplength=460).pack(anchor="w", pady=(8, 4))
        self.label(body, "Nothing was sent anywhere and you can keep using FirstNote Studio. To report it, press Copy error details "
                         "and paste them into a new issue on the project page.", "small", wraplength=460).pack(anchor="w", pady=(0, 6))
        if path:
            self.label(body, f"Saved on your computer: {path}", "small", wraplength=460).pack(anchor="w")
        self.error_more = self.label(body, "", "small")
        self.error_more.pack(anchor="w")
        self.last_error_details = details
        row = tk.Frame(body, bg=c["card"])
        row.pack(fill="x", pady=(12, 0))
        self.error_copy = FlatButton(row, "Copy error details", lambda: self.copy_text(details_text()), self)
        self.error_copy.pack(side="left")
        FlatButton(row, "Project page", self.open_project_page, self, kind="secondary").pack(side="left", padx=8)
        FlatButton(row, "OK", win.destroy, self, kind="secondary").pack(side="right")
        self.error_count = 1

        def details_text():
            return read_log() or details

    def copy_text(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update_idletasks()
        self.set_status("Copied. Paste it into your bug report.")

    def copy_error_log(self):
        text = read_log()
        if not text:
            self.set_status("There are no errors saved on this computer.")
            return
        self.copy_text(text)

    def set_status(self, text):
        def show():
            self.status_text.set(text)
            if text and not text.startswith("Ready") and (not self.status_log or self.status_log[-1] != text):
                self.status_log.append(text)
                del self.status_log[:-30]
        self.ui(show)

    def set_progress(self, done, total):
        def draw():
            self.progress.delete("all")
            self._progress_exact = bool(total and done > 0 and done < total)
            if self._progress_exact:
                rounded(self.progress, 0, 0, max(6, 180 * min(1, done / total)), 6, 3, fill=self.c["accent"], outline="")
        self.ui(draw)

    def background(self, fn, *args):
        def wrapper():
            self._busy += 1
            try:
                fn(*args)
            except Exception as e:
                from .audio import AudioError
                from .record import RecordError
                if isinstance(e, (AudioError, RecordError, OSError)):          # problems with a file, the microphone or the network
                    msg = str(e)
                    self.ui(lambda: messagebox.showerror("FirstNote Studio", msg))
                else:                                                         # a bug: keep the details for a report
                    info = sys.exc_info()
                    self.ui(lambda: self.show_error(*info))
                self.set_status("")
            finally:
                self._busy -= 1
                if self._busy <= 0:
                    self.ui(lambda: self.progress.delete("all") if not self._progress_exact else None)
        threading.Thread(target=wrapper, daemon=True).start()

    # ---------- actions ----------

    def _startup(self):
        from .selfcheck import run
        problems = [m for ok, m in run(self.lib_path) if not ok]
        if problems:
            self.set_status("Self-check: " + "; ".join(problems))
        if self.prefs["check_updates_on_start"]:  # off unless the user turned it on
            self._check_updates(quiet=True)
        if self.prefs["update_library_weekly"]:  # also off unless turned on
            from . import sources
            from .library import Library
            lib = Library(self.lib_path)
            try:
                if sources.due_for_weekly_update(lib):
                    self.set_status("Looking for new songs for your library...")
                    sources.update_all(lib)
                    self.set_status("Your library is up to date.")
            finally:
                lib.close()

    def check_updates(self):
        self.background(self._check_updates, False)

    def _check_updates(self, quiet):
        from .updater import app_location, check_full
        try:
            found = check_full()
        except Exception as e:
            if not quiet:
                self.ui(lambda: messagebox.showinfo("Updates", f"Couldn't reach GitHub to check: {e}"))
            return
        if found:
            can_install = bool(app_location() and found.get("asset") and found.get("sums_url"))
            def ask():
                if can_install:
                    if messagebox.askyesno("Update available",
                                           f"Version {found['version']} is out (you have {__version__}).\n\nInstall it now? "
                                           "FirstNote Studio will close and open again. Your settings and library are kept."):
                        self.background(self._install_update, found)
                elif messagebox.askyesno("Update available", f"Version {found['version']} is out. Download it now?"):
                    webbrowser.open(found["url"])
            self.ui(ask)
        elif not quiet:
            self.ui(lambda: messagebox.showinfo("Updates", f"You have the latest version ({__version__})."))

    def _install_update(self, found):
        from .updater import install
        install(found, progress=self.set_status)
        self.set_status("Restarting with the new version...")
        self.ui(self.root.destroy)

    def toggle_auto_update(self):
        from . import settings
        self.prefs["check_updates_on_start"] = self.auto_update.get()
        settings.save(self.prefs)

    def open_paths(self, paths):
        """A file dropped on the app icon: MIDI opens in the editor too, and every file gets checked."""
        for p in paths:
            if os.path.isfile(p) and p.lower().endswith(".firstnote"):
                self.show_page("studio")
                self._studio().open_path(p)
                break
            if os.path.isfile(p):
                self.show_page("check")
                self.start_check(p)
                break

    def _root_resized(self, event):
        """The window got narrower while the Studio's side panel was on: turn the panel off (once the resizing settles) so the piano roll
        keeps its buttons instead of being squeezed."""
        if event.widget is not self.root or self.page_name != "studio" or not getattr(self, "studio_inspector", False):
            return
        if getattr(self, "_resize_job", None):
            self.root.after_cancel(self._resize_job)

        def settle():
            self._resize_job = None
            from .studio_page import INSPECTOR_MIN_WINDOW
            if self.page_name == "studio" and getattr(self, "studio_inspector", False) and self.root.winfo_width() < INSPECTOR_MIN_WINDOW:
                self.studio_inspector = False
                self.show_page("studio")
                self.set_status(f"The window is narrower than {INSPECTOR_MIN_WINDOW} pixels, so the inspector was turned off to keep the piano roll roomy.")

        self._resize_job = self.root.after(250, settle)

    def _bind_shortcuts(self):
        """Ctrl (Cmd on a Mac) + O opens a file, 1-4 switch pages, Enter checks the melody you are writing."""
        mod = "Command" if sys.platform == "darwin" else "Control"
        self.root.bind(f"<{mod}-o>", lambda e: self.pick_and_check())
        self.root.bind(f"<{mod}-b>", lambda e: self.toggle_slim_rail())
        self.root.bind(f"<{mod}-t>", lambda e: self.flip_light_dark())
        self.root.bind(f"<{mod}-slash>", lambda e: self.show_shortcuts())
        for key in ("plus", "equal"):
            self.root.bind(f"<{mod}-{key}>", lambda e: self.step_text_size(+1))
        self.root.bind(f"<{mod}-minus>", lambda e: self.step_text_size(-1))
        for n, page in enumerate(("check", "write", "studio", "record", "learn", "library", "history", "help", "settings"), 1):
            self.root.bind(f"<{mod}-Key-{n}>", lambda e, k=page: self.show_page(k))
        self.root.bind(f"<{mod}-Return>", lambda e: self.page_name == "write" and self.check_typed())
        # Studio keys (they do nothing while you are typing in a box)
        def studio_key(fn):
            def handler(e):
                if self.page_name == "studio" and self.studio is not None and e.widget.winfo_class() not in ("Entry", "Text", "Listbox"):
                    fn()
                    return "break"
            return handler
        self.root.bind("<space>", studio_key(lambda: self.studio.toggle_play()))
        self.root.bind(f"<{mod}-z>", studio_key(lambda: self.studio.undo()))
        self.root.bind(f"<{mod}-Z>", studio_key(lambda: self.studio.redo()))               # Ctrl+Shift+Z
        self.root.bind(f"<{mod}-y>", studio_key(lambda: self.studio.redo()))
        self.root.bind(f"<{mod}-s>", studio_key(lambda: self.studio.save_song()))
        self.root.bind("<t>", studio_key(lambda: self.studio.tap()))
        self.root.bind(f"<{mod}-a>", studio_key(lambda: self.studio.pick("all")))
        self.root.bind(f"<{mod}-c>", studio_key(lambda: self.studio.copy_picked()))
        self.root.bind(f"<{mod}-x>", studio_key(lambda: self.studio.copy_picked(cut=True)))
        self.root.bind(f"<{mod}-d>", studio_key(lambda: self.studio.duplicate_picked()))
        self.root.bind(f"<{mod}-v>", studio_key(lambda: self.studio.paste_picked()))
        self.root.bind("<Delete>", studio_key(lambda: self.studio.delete_picked()))
        self.root.bind("<BackSpace>", studio_key(lambda: self.studio.delete_picked()))
        # arrows move picked notes; with nothing picked, Left and Right turn the page as before
        self.root.bind("<Left>", studio_key(lambda: self.studio.move_picked(-1, 0) or self.studio.page(-1)))
        self.root.bind("<Right>", studio_key(lambda: self.studio.move_picked(+1, 0) or self.studio.page(+1)))
        self.root.bind("<Shift-Up>", studio_key(lambda: self.studio.move_picked(0, +12)))              # a whole octave
        self.root.bind("<Shift-Down>", studio_key(lambda: self.studio.move_picked(0, -12)))
        self.root.bind("<Shift-Left>", studio_key(lambda: self.studio.move_picked(-4, 0) or self.studio.page(-1)))   # a whole beat
        self.root.bind("<Shift-Right>", studio_key(lambda: self.studio.move_picked(+4, 0) or self.studio.page(+1)))
        self.root.bind("<Up>", studio_key(lambda: self.studio.move_picked(0, +1)))
        self.root.bind("<Down>", studio_key(lambda: self.studio.move_picked(0, -1)))

    AUTOSAVE_MS = 45000

    def wav_loudness(self):
        """How loud saved WAV files are (Settings > Saving WAV files): "peak", "streaming" or "loud"."""
        from . import studio
        value = self.prefs.get("wav_loudness", "peak")
        return value if value in studio.WAV_LOUDNESS else "peak"

    def set_wav_loudness(self, value):
        from . import settings, studio
        self.prefs["wav_loudness"] = value if value in studio.WAV_LOUDNESS else "peak"
        try:
            settings.save(self.prefs)
        except OSError:
            pass
        self.set_status({"peak": "WAV files are saved with their loudest peak just under full scale.",
                         "streaming": "WAV files are saved at about -14 dB average loudness, like songs on streaming sites.",
                         "loud": "WAV files are saved loud, at about -9 dB average."}[self.prefs["wav_loudness"]])

    def autosave_ms(self):
        """How often the Studio copies unsaved work (Settings > Saving), in milliseconds; 0 means never."""
        try:
            secs = int(self.prefs.get("autosave_seconds", 45))
        except (TypeError, ValueError):
            secs = 45
        return max(0, secs) * 1000

    def set_density(self, name):
        from . import settings
        self.prefs["density"] = name if name in DENSITIES else "normal"
        try:
            settings.save(self.prefs)
        except OSError:
            pass
        self.build()

    def stat_tile(self, parent, number, caption):
        """A small rounded tile with a big number and a few words under it."""
        c = self.c
        w = max(150, self.f_title.measure(number) + 40, self.f_small.measure(caption) + 32)
        cv = tk.Canvas(parent, width=w, height=78, bg=parent["bg"], highlightthickness=0, bd=0)
        rounded(cv, 1, 1, w - 1, 77, 12, fill=mix(c["card"], c["accent"], 0.10), outline=mix(c["line"], c["accent"], 0.3))
        cv.create_text(16, 30, text=number, anchor="w", fill=c["text"], font=self.f_title)
        cv.create_text(17, 58, text=caption, anchor="w", fill=c["muted"], font=self.f_small)
        return cv

    def empty_state(self, parent):
        """What the results area shows before a check: three plain steps, with a picture of a gauge, instead of a lonely line of text."""
        c = self.c
        box = tk.Frame(parent, bg=c["card"])
        box.pack(fill="x", pady=(4, 6))
        g = tk.Canvas(box, width=130, height=76, bg=c["card"], highlightthickness=0, bd=0)
        g.pack(side="left", padx=(0, 18))
        draw_gauge(g, 65, 62, 52, 0.0, c)
        steps = tk.Frame(box, bg=c["card"])
        steps.pack(side="left", fill="x", expand=True)
        self.label(steps, "Your result will appear here", "body").pack(anchor="w")
        for n, text in enumerate(("Choose a file, a folder or a recording above.", "Wait a few seconds while it listens.",
                                  "Read the colour badge and the plain-words note under it."), 1):
            self.label(steps, f"{n}.  {text}", "small").pack(anchor="w", pady=1)

    def next_tip(self):
        from . import tips
        self.tip_step += 1
        self.tip_label.config(text=tips.tip_for(time.time() // 86400, self.tip_step))

    def flip_light_dark(self):
        """Ctrl+T: switch between a dark look and a light look (it remembers the one you came from)."""
        now = self.prefs.get("theme", "dark")
        if now in LIGHT_LOOKS:
            self.prefs["light_look"] = now
            self.set_theme(self.prefs.get("dark_look") or "dark")
        else:
            self.prefs["dark_look"] = now
            self.set_theme(self.prefs.get("light_look") or "light")
        self.set_status(f"Switched to the {self.prefs['theme'].capitalize()} look (Ctrl+T switches back).")

    def rail_width(self):
        """How wide the side rail is: icons only when it is slim, else wide enough for the names at the chosen text size."""
        if self.prefs.get("slim_rail"):
            return 58
        return int(200 * TEXT_SIZES.get(self.prefs.get("text_size"), 1.0))

    def toggle_slim_rail(self):
        from . import settings
        self.prefs["slim_rail"] = not self.prefs.get("slim_rail")
        try:
            settings.save(self.prefs)
        except OSError:
            pass
        self.build()
        self.set_status("The side rail now shows icons only (Ctrl+B brings the names back)." if self.prefs["slim_rail"] else "The side rail shows names again.")

    SHORTCUT_LIST = [
        ("Everywhere", [("Ctrl+O (Cmd+O)", "Open a file to check"), ("Ctrl+1 to 9", "Go to a page (Check, Write, Studio, Record, Learn, Library, History, Help, Settings)"),
                        ("Ctrl+plus / Ctrl+minus", "Bigger or smaller text"), ("Ctrl+B (Cmd+B)", "Slim or wide side rail"), ("Ctrl+T (Cmd+T)", "Switch between a dark and a light look"), ("Ctrl+/ (Cmd+/)", "This list of shortcuts"),
                        ("Esc", "Leave the box you are typing in")]),
        ("In FirstNote Studio", [("Space", "Play or stop"), ("Ctrl+Z / Ctrl+Shift+Z", "Undo / redo"), ("T", "Tap the tempo"), ("Shift+arrows", "Move the selected notes by octave or beat"),
                                 ("Shift+drag", "Pick notes with a box"), ("Right-click", "A menu for the track, note or empty space under the pointer")]),
        ("Write notes", [("Ctrl+Enter", "Check the melody you wrote"), ("A S D F ...", "Play the keyboard piano")]),
    ]

    def show_shortcuts(self):
        """A window listing the keyboard shortcuts, for people who prefer the keyboard."""
        c = self.c
        old = getattr(self, "shortcut_win", None)
        if old is not None:
            try:
                old.destroy()
            except tk.TclError:
                pass
        win = self.shortcut_win = tk.Toplevel(self.root, bg=c["bg"])
        win.title("Keyboard shortcuts")
        win.transient(self.root)
        body = tk.Frame(win, bg=c["card"], padx=18, pady=16)
        body.pack(fill="both", expand=True, padx=10, pady=10)
        self.label(body, "Keyboard shortcuts", "h2").pack(anchor="w")
        for title, rows in self.SHORTCUT_LIST:
            self.label(body, title, "small").pack(anchor="w", pady=(10, 2))
            for keys, what in rows:
                row = tk.Frame(body, bg=c["card"])
                row.pack(fill="x", pady=1)
                tk.Label(row, text=keys, width=24, anchor="w", font=self.f_mono, bg=c["card"], fg=c["accent"]).pack(side="left")
                tk.Label(row, text=what, anchor="w", font=self.f_small, bg=c["card"], fg=c["text"], wraplength=420, justify="left").pack(side="left")
        FlatButton(body, "Close", win.destroy, self, kind="secondary").pack(anchor="e", pady=(12, 0))
        win.bind("<Escape>", lambda e: win.destroy())

    def show_messages(self):
        """A window with the last messages from the bar at the bottom, newest first (they vanish from the bar when the next one arrives)."""
        c = self.c
        old = getattr(self, "messages_win", None)
        if old is not None:
            try:
                old.destroy()
            except tk.TclError:
                pass
        win = self.messages_win = tk.Toplevel(self.root, bg=c["bg"])
        win.title("Recent messages")
        win.transient(self.root)
        body = tk.Frame(win, bg=c["card"], padx=18, pady=16)
        body.pack(fill="both", expand=True, padx=10, pady=10)
        self.label(body, "Recent messages", "h2").pack(anchor="w")
        box = tk.Text(body, width=80, height=14, font=self.f_small, bg=c["entry"], fg=c["text"], relief="flat", highlightthickness=0, wrap="word")
        box.pack(fill="both", expand=True, pady=(8, 0))
        box.insert("1.0", "\n\n".join(reversed(self.status_log)) or "Nothing yet: messages from the bar at the bottom collect here.")
        box.config(state="disabled")
        FlatButton(body, "Close", win.destroy, self, kind="secondary").pack(anchor="e", pady=(12, 0))
        win.bind("<Escape>", lambda e: win.destroy())

    def apply_text_size(self):
        """Make every font the size chosen in Settings > Comfort (the fonts are shared, so the whole window follows)."""
        scale = TEXT_SIZES.get(self.prefs.get("text_size"), 1.0)
        for name, size in FONT_SIZES.items():
            getattr(self, name).configure(size=max(8, round(size * scale)))
        w, h = int(1040 * scale ** 1.5), int(740 * scale)                    # bigger writing needs a bigger smallest window (but never more than the screen)
        w, h = min(w, self.root.winfo_screenwidth()), min(h, self.root.winfo_screenheight())
        self.root.minsize(w, h)
        if self.root.winfo_width() < w or self.root.winfo_height() < h:
            self.root.geometry(f"{max(w, self.root.winfo_width())}x{max(h, self.root.winfo_height())}")

    def set_text_size(self, name):
        from . import settings
        self.prefs["text_size"] = name if name in TEXT_SIZES else "normal"
        try:
            settings.save(self.prefs)
        except OSError:
            pass
        self.apply_text_size()
        self.build()

    def toggle_follow_clock(self):
        from . import settings
        self.prefs["follow_clock"] = bool(self.clock_var.get())
        try:
            settings.save(self.prefs)
        except OSError:
            pass
        if self.prefs["follow_clock"]:
            want = look_for_hour(self.prefs, time.localtime().tm_hour)
            if want != self.prefs.get("theme"):
                self.set_theme(want)
                self.set_status(f"The {want.capitalize()} look fits the time of day. It changes each time FirstNote Studio starts.")

    def toggle_calm_header(self):
        from . import settings
        self.prefs["calm_header"] = bool(self.calm_var.get())
        try:
            settings.save(self.prefs)
        except OSError:
            pass

    def surprise_look(self):
        """Switch to a look picked at random (never the one you have now)."""
        import random
        options = [k for k in THEMES if k != self.prefs.get("theme", "dark")]
        self.set_theme(random.choice(options))
        self.set_status(f"Surprise: the {self.prefs['theme'].capitalize()} look.")

    def set_autosave(self, seconds):
        from . import settings
        self.prefs["autosave_seconds"] = int(seconds)
        try:
            settings.save(self.prefs)
        except OSError:
            pass
        try:
            self.root.after_cancel(self._autosave_job)
        except (AttributeError, tk.TclError, ValueError):
            pass
        if seconds:
            self._autosave_job = self.root.after(self.autosave_ms(), self.autosave_tick)
        self.set_status("Autosave is off." if not seconds else f"Autosave: every {seconds} seconds while a song has unsaved changes.")

    def autosave_tick(self):
        """Every 45 seconds, copy a song with unsaved changes to the autosave file (the Studio's Recent button offers it back after a crash)."""
        try:
            from . import studio
            proj = getattr(self, "project", None)
            if proj is not None and getattr(self, "project_dirty", False) and not studio.is_empty(proj):
                studio.write_autosave(proj)
        except Exception:                                           # an autosave must never disturb the work
            pass
        try:
            if self.autosave_ms():
                self._autosave_job = self.root.after(self.autosave_ms(), self.autosave_tick)
        except tk.TclError:
            pass

    def remember_studio_recent(self, path):
        from . import settings
        values = self.prefs
        values["studio_recent"] = ([path] + [f for f in values.get("studio_recent", []) if f != path])[:8]
        try:
            settings.save(values)
        except OSError:
            pass

    def remember_recent(self, path):
        from . import settings
        settings.add_recent(self.prefs, path)
        try:
            settings.save(self.prefs)
        except OSError:
            pass                       # a list of recent files is a nicety, never worth an error

    def hear_result(self):
        r = getattr(self, "last_result", None)
        if r and r["notes"]:
            from .notation import play
            try:
                play(r["notes"], r.get("tempo") or 120)
            except Exception as e:
                messagebox.showinfo("Hear it", f"Couldn't play the sound: {e}")

    def save_report(self):
        r = getattr(self, "last_result", None)
        if not r:
            return
        from .checker import format_report
        name = os.path.splitext(os.path.basename(r["file"]))[0] + " - FirstNote report.txt"
        path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text file", "*.txt")], initialfile=name)
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(format_report(r) + "\n")
            self.set_status(f"Saved {os.path.basename(path)}.")

    def pick_and_check_folder(self):
        folder = filedialog.askdirectory(title="Pick a folder of beats or melodies")
        if folder:
            self.set_status("Looking through the folder...")
            self.background(self._check_folder, folder)

    def _check_folder(self, folder):
        """Check every song or MIDI file in a folder (up to 50) one after the other. Results go to History."""
        from . import history
        from .audio import AUDIO_EXTENSIONS
        from .checker import check
        from .library import Library
        from .midi import MIDI_EXTENSIONS
        types = AUDIO_EXTENSIONS | set(MIDI_EXTENSIONS)
        files = sorted(os.path.join(d, n) for d, _, names in os.walk(folder) for n in names
                       if os.path.splitext(n)[1].lower() in types)[:50]
        if not files:
            self.ui(lambda: messagebox.showinfo("Check a folder", "No songs or MIDI files found in that folder."))
            self.set_status("")
            return
        lib = Library(self.lib_path)
        skipped = 0
        try:
            for i, f in enumerate(files):
                self.set_status(f"Checking {os.path.basename(f)} ({i + 1} of {len(files)})...")
                self.set_progress(i, len(files))
                try:
                    history.add(history.entry_from(check(f, lib)))
                except Exception:
                    skipped += 1       # a damaged file must not stop the rest
        finally:
            lib.close()
        self.set_progress(0, 1)
        self.set_status(f"Checked {len(files) - skipped} files" + (f"; {skipped} could not be read" if skipped else "")
                        + ". See the History page.")
        self.ui(lambda: self.show_page("history"))

    # ---------- page: history ----------

    def page_history(self):
        from . import history
        c = self.c
        top = self.card(self.main)
        self.label(top, "Your recent checks", "h2").pack(anchor="w")
        self.label(top, "Your recent checks, newest first. This list is kept only on this computer (file names and "
                        "results, never the music).", "small", wraplength=640).pack(anchor="w", pady=(4, 10))
        row = tk.Frame(top, bg=c["card"])
        row.pack(anchor="w")
        FlatButton(row, "Save as spreadsheet...", self.export_history, self, kind="secondary").pack(side="left")
        FlatButton(row, "Clear history", self.clear_history, self, kind="secondary").pack(side="left", padx=8)
        items = history.load()
        box = self.card(self.main)
        if not items:
            self.label(box, "Nothing here yet. Check a song and it will show up.", "small").pack(anchor="w")
        palette = {"VERY CLOSE": c["bad"], "CLOSE": c["warn"], "SOME LIKENESS": c["accent2"], "DIFFERENT": c["good"]}
        for e in items[:30]:
            line = tk.Frame(box, bg=c["card"])
            line.pack(fill="x", pady=3)
            tk.Label(line, text=e["verdict"], font=self.f_small, fg="#ffffff", bg=palette.get(e["verdict"], c["muted"]),
                     width=14, pady=2).pack(side="left")
            bar = tk.Canvas(line, width=84, height=12, bg=c["card"], highlightthickness=0, bd=0)       # a small bar showing how close the closest match was
            bar.pack(side="right", padx=(8, 8))
            share = max(0.0, min(1.0, float(e.get("score") or 0)))
            rounded(bar, 0, 2, 83, 10, 4, fill=mix(c["card"], c["line"], 0.8), outline="")
            if share > 0.02:
                rounded(bar, 0, 2, max(8, 83 * share), 10, 4, fill=palette.get(e["verdict"], c["muted"]), outline="")
            info = tk.Frame(line, bg=c["card"])
            info.pack(side="left", fill="x", expand=True, padx=10)
            self.label(info, os.path.basename(e["file"]), "body").pack(anchor="w")
            closest = f" · closest: {e['closest']} ({e['score']:.0%})" if e["closest"] else ""
            self.label(info, f"{e['when']} · {e['notes']} notes{closest}", "small").pack(anchor="w")
            if os.path.isfile(e["file"]):
                FlatButton(line, "Check again", lambda f=e["file"]: (self.show_page("check"), self.start_check(f)),
                           self, kind="secondary").pack(side="right")
        if len(items) > 30:
            self.label(box, f"Showing the newest 30 of {len(items)}. Save as spreadsheet to see them all.", "small").pack(anchor="w", pady=(8, 0))

    def export_history(self):
        from . import history
        items = history.load()
        if not items:
            messagebox.showinfo("History", "There is nothing to save yet.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("Spreadsheet (CSV)", "*.csv")],
                                            initialfile="FirstNote history.csv")
        if path:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(history.to_csv(items))
            self.set_status(f"Saved {os.path.basename(path)}.")

    def clear_history(self):
        from . import history
        if messagebox.askyesno("Clear history", "Remove the list of past checks from this computer?"):
            history.clear()
            self.show_page("history")

    # ---------- page: help ----------

    HELP = [
        ("Getting started", [
            "1. On Song library, add the free song collections. They are what your music gets compared with.",
            "2. On Check a song, choose a file (or a whole folder), or hum into the Record page.",
            "3. Read the colour badge and the plain-words note under it. Click Hear what FirstNote Studio heard to make sure "
            "it listened to the right part.",
        ]),
        ("Making a song in FirstNote Studio", [
            "FirstNote Studio is a small song maker. Click notes into the piano roll, pick a sound for each track, fill the drum "
            "grid (or pick a preset), and press Play.",
            "Press Sounds... above the editor (or click the sound name on a track) to open the sound browser: 394 instruments, 500+ presets, with a search box. Press Design a sound... there to shape your own.",
            "Tune opens knobs for tuning (octave, semitones, fine tune, attack, release, tone). Rack is the effects rack for that track (29 effects, including Denoise, Auto-tune with a key finder and pitch graph, Harmonizer, Robot voice, Vocoder, Gater, Octaver, Auto-wah and Resonator; up to 10 in a row, each with its own knobs, on/off dot and presets), and Master effects is the same rack for the whole song. Comp takes... (when you have two or more recordings) lets you pick the best bar from each take. Presets... opens the Preset menu: 815 factory presets for sounds, effects, effect chains, track setups, master chains, beats and kits, with search and favourites, and you can save your own. Double-click a knob to reset it. Each track has its own colour, and the little meter next to the clock shows how loud the song is while it plays.",
            "Record a take opens the Record page. It has a mic setup panel (pick the input, set the gain, test the level, use the tuner, count-in and click) and a list of your takes; nothing records until you click Record, and a red banner shows while the microphone is on. Then choose Use in Studio (it becomes an audio track) or Turn into notes (your hum becomes a melody you can edit). Right-click a take for clean-up and mic chains.",
            "Pan places each track left or right (mixer strip, Inspector or right-click), and the Volume lane button under the track list opens a volume lane above the piano roll you draw on (click to add points, drag to move, right-click for fade in, fade out and duck). Right-click a track, a note, a mixer strip or a recording for the quick menus (rename, duplicate, humanize, quantize, denoise, normalize, fade, trim, louder, quieter, repeat to fill the song, split). Inspector shows the picked track on the right in a wide window. Settings has Dark, Studio grey, Midnight, Forest and Light looks.",
            "Save keeps the whole song in one .firstnote file. Export WAV or Export MIDI sends it to GarageBand, Logic, FL Studio or BandLab.",
            "Check this project looks at each melody track and at the whole song, and compares them with the library, the same as Check a song does.",
        ]),
        ("What the results mean", [
            "VERY CLOSE (80% and up): a stretch of your tune is almost the same as an existing song. Change it.",
            "CLOSE (60 to 79%): clearly similar. Worth changing a few notes or the rhythm.",
            "SOME LIKENESS (40 to 59%): a common phrase. Probably fine.",
            "DIFFERENT: nothing in your library is similar. That is good news, but it only covers the songs you added.",
            "NOT ENOUGH TO CHECK: fewer than 5 notes were heard, so there was nothing to compare.",
        ]),
        ("Tips for the best results", [
            "A solo melody (a hum, a lead line, a MIDI export) is checked most precisely. Full songs work too.",
            "MIDI files from your DAW are exact: no listening is needed.",
            "The more song collections you add, the wider the check. Use Library search to see what you have.",
            "It still catches copies in another key or speed, and a copied hook inside a longer song.",
            "No luck with MP3 or M4A? Install the free ffmpeg tool, or export a WAV from your DAW.",
        ]),
        ("Shortcuts", [
            "Ctrl+O (Cmd+O on a Mac): open a file.   Ctrl+1 to 9: switch pages.   In FirstNote Studio: Space plays or stops, T (or a click on the word Tempo) taps the tempo, Ctrl+Z (Cmd+Z) undoes and Ctrl+Shift+Z (or Ctrl+Y) redoes, Ctrl+S (Cmd+S) saves, arrow keys move between bars.",
            "Write notes: a piece has parts (up to 6). Each notes part has its own Studio sound; write chords as C4+E4+G4:2 or pick Chords above the piano; pick a Scale to dim keys outside it. A S D F G H J are the white keys, W E T Y U the black keys. Save to the Studio sends the piece to the Studio. Ctrl+Enter checks your melody.",
        ]),
        ("Your privacy", [
            "Your music never leaves your computer. The internet is only used when you click Add, Update, Search or "
            "Check for updates. Nothing records unless you click Start in the Record window, and a red banner shows while it does.",
            "FirstNote Studio is an early warning, not legal advice. When in doubt, talk to a music lawyer.",
        ]),
    ]

    def page_help(self):
        for title, lines in self.HELP:
            box = self.card(self.main)
            self.label(box, title, "h2").pack(anchor="w", pady=(0, 6))
            for line in lines:
                self.label(box, line, "body", wraplength=700).pack(anchor="w", pady=2)
        box = self.card(self.main)
        self.label(box, "If something goes wrong", "h2").pack(anchor="w", pady=(0, 6))
        self.label(box, "If FirstNote Studio shows an error box, nothing is lost and you can keep working. The details are saved on this "
                        "computer only. Copy them here and paste them into a bug report on the project page.", "body",
                   wraplength=700).pack(anchor="w", pady=2)
        brow = tk.Frame(box, bg=self.c["card"])
        brow.pack(fill="x", pady=(8, 0))
        FlatButton(brow, "Copy error log", self.copy_error_log, self, kind="secondary").pack(side="left")
        FlatButton(brow, "Clear error log", self.clear_error_log, self, kind="secondary").pack(side="left", padx=8)
        row = tk.Frame(self.main, bg=self.c["bg"])
        row.pack(fill="x")
        FlatButton(row, "Run self-check", self.selfcheck_from_help, self, kind="secondary").pack(side="left")
        FlatButton(row, "Project page (opens your browser)", self.open_project_page, self, kind="secondary").pack(side="left", padx=8)

    def clear_error_log(self):
        from .library import data_dir
        try:
            os.remove(os.path.join(data_dir(), "error.log"))
        except OSError:
            pass
        self.set_status("Error log cleared.")

    def selfcheck_from_help(self):
        self.show_page("settings")
        self.selfcheck()

    def open_project_page(self):
        import webbrowser
        from . import UPDATE_REPO
        webbrowser.open(f"https://github.com/{UPDATE_REPO}")

    def pick_and_check(self):
        path = filedialog.askopenfilename(title="Pick your beat or melody")
        if path:
            self.start_check(path)

    def start_check(self, path):
        self.remember_recent(path)
        self.set_status(f"Listening to {os.path.basename(path)}...")
        self.background(self._check, path)

    def _check(self, path):
        from .checker import check
        from .library import Library
        lib = Library(self.lib_path)
        try:
            r = check(path, lib)
        finally:
            lib.close()
        self._finish_check(r)

    def open_musipedia(self, r):
        from . import online
        online.open_musipedia(r["notes"])
        self.set_status("Opened Musipedia's melody search in your browser.")

    def _check_project(self, p):
        from . import history
        from .checker import check_project
        from .library import Library
        lib = Library(self.lib_path)
        try:
            res = check_project(p, lib)
        finally:
            lib.close()
        r = res["overall"]
        history.add(history.entry_from(r))
        from .notes import parsons
        self.contour = parsons(r["notes"])
        mel = [h for h in r["hits"] if h.kind == "melody"]

        def show():
            if self.page_name != "check":
                self.show_page("check")
            self.show_results(r, res["tracks"], res.get("skipped"))
            self.query.set(mel[0].title if mel else "")
        self.ui(show)
        self.set_status("Done. Nothing was uploaded.")

    def _finish_check(self, r):
        from . import history
        from .notes import parsons
        history.add(history.entry_from(r))
        self.contour = parsons(r["notes"])
        mel = [h for h in r["hits"] if h.kind == "melody"]
        suggestion = mel[0].title if mel else ""
        def show():
            if self.page_name != "check":
                self.show_page("check")
            self.show_results(r)
            self.query.set(suggestion)
        self.ui(show)
        self.set_status("Done. Nothing was uploaded.")

    def web_search(self):
        from . import websearch
        settings = websearch.load_settings()
        if settings is None:  # first time: let the user choose
            self.search_settings(then_search=True)
            return
        opened = websearch.search(settings, self.query.get(), self.contour)
        if opened:
            self.set_status("Searching on " + ", ".join(name for name, _ in opened))
        else:
            messagebox.showinfo("Search", "Type something to search for, or check a melody first.")

    def search_settings(self, then_search=False):
        SearchSettings(self, on_save=self.web_search if then_search else None)

    def selfcheck(self):
        from .selfcheck import run
        lines = [("OK  " if ok else "Note  ") + m for ok, m in run(self.lib_path)]
        self.health.config(text="\n".join(lines))


class SearchSettings:
    """Pick search engines (one or several), the browser, and add your own engines."""

    def __init__(self, app, on_save=None):
        from . import websearch
        self.ws, self.app, self.on_save = websearch, app, on_save
        c = app.c
        self.settings = websearch.load_settings() or {"engines": list(websearch.DEFAULT_ENGINES),
                                                      "custom": {}, "browser": "System default"}
        self.win = tk.Toplevel(app.root, bg=c["bg"])
        self.win.title("Search engines")
        self.win.transient(app.root)
        body = tk.Frame(self.win, bg=c["card"], padx=22, pady=18)
        body.pack(fill="both", expand=True, padx=14, pady=14)

        app.label(body, "Search with", "h2").pack(anchor="w")
        app.label(body, "Pick one or more. More engines search wider.", "small").pack(anchor="w", pady=(2, 8))
        self.box = tk.Frame(body, bg=c["card"])
        self.box.pack(fill="x", pady=(0, 12))
        self.vars = {}
        self._fill_engines()

        app.label(body, "Open results in", "body").pack(anchor="w")
        self.browser = tk.StringVar(value=self.settings.get("browser", "System default"))
        menu = app.dropdown(body, websearch.browsers_for_this_computer(), self.browser)
        menu.pack(anchor="w", pady=(4, 12))

        app.label(body, "Add your own engine (put {q} where the search words go)", "small").pack(anchor="w")
        row = tk.Frame(body, bg=c["card"])
        row.pack(fill="x", pady=6)
        self.new_name, self.new_url = tk.StringVar(), tk.StringVar(value="https://")
        app.entry(row, self.new_name, width=14).pack(side="left", ipady=4)
        app.entry(row, self.new_url, width=40).pack(side="left", padx=6, ipady=4)
        FlatButton(row, "Add", self._add, app, kind="secondary").pack(side="left")

        buttons = tk.Frame(body, bg=c["card"])
        buttons.pack(fill="x", pady=(14, 0))
        FlatButton(buttons, "Save", self._save, app).pack(side="right")
        FlatButton(buttons, "Cancel", self.win.destroy, app, kind="secondary").pack(side="right", padx=8)

    def _fill_engines(self):
        c = self.app.c
        for w in self.box.winfo_children():
            w.destroy()
        chosen = set(self.settings.get("engines", []))
        for k, name in enumerate(self.ws.all_engines(self.settings)):
            var = self.vars.get(name) or tk.BooleanVar(value=name in chosen)
            self.vars[name] = var
            tk.Checkbutton(self.box, text=name, variable=var, font=self.app.f_small, bg=c["card"], fg=c["text"],
                           selectcolor=c["card2"], activebackground=c["card"], activeforeground=c["text"],
                           highlightthickness=0).grid(row=k // 2, column=k % 2, sticky="w", padx=(0, 18), pady=1)

    def _add(self):
        try:
            self.ws.add_custom_engine(self.settings, self.new_name.get(), self.new_url.get())
        except ValueError as e:
            messagebox.showerror("Add engine", str(e), parent=self.win)
            return
        self.vars[self.new_name.get().strip()] = tk.BooleanVar(value=True)
        self.new_name.set("")
        self.new_url.set("https://")
        self._fill_engines()

    def _save(self):
        engines = [name for name, var in self.vars.items() if var.get()]
        if not engines:
            messagebox.showerror("Search engines", "Pick at least one search engine.", parent=self.win)
            return
        self.settings["engines"] = engines
        self.settings["browser"] = self.browser.get()
        self.ws.save_settings(self.settings)
        self.win.destroy()
        if self.on_save:
            self.on_save()


def _rgb(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def log_problem(text):
    """Keep the details of an unexpected error in a small file on this computer (never sent anywhere)."""
    from .library import data_dir
    path = os.path.join(data_dir(), "error.log")
    try:
        old = open(path, encoding="utf-8").read()[-20000:] if os.path.exists(path) else ""
        with open(path, "w", encoding="utf-8") as f:
            f.write(old + "\n" + text)
    except OSError:
        return None
    return path


def error_details(kind, value, tb):
    """Everything useful for a bug report, with no personal information: version, system and the error."""
    import platform
    import time
    import traceback
    head = (f"FirstNote Studio {__version__} on {platform.platform()} (Python {platform.python_version()}), "
            f"{time.strftime('%Y-%m-%d %H:%M:%S')}")
    return head + "\n" + "".join(traceback.format_exception(kind, value, tb))


def read_log():
    """The saved error details, or an empty string."""
    from .library import data_dir
    try:
        with open(os.path.join(data_dir(), "error.log"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def run():
    root = tk.Tk()
    app = App(root)
    from . import license_page
    if not license_page.gate(app):                 # only when purchase keys are switched on (1.0): no key, no use
        return 0
    root.report_callback_exception = app.show_error
    app.on_error = app.show_error
    app.catch_stop_signals()
    root.mainloop()
    return 0
