"""The Preset menu window: search and use every preset (sounds, track setups, effect chains, beats, kits), keep favourites, save your own."""

import tkinter as tk
from tkinter import messagebox, simpledialog

from . import presets, studio

SHOWN = 400          # the list shows at most this many matches (type to narrow it down)


class PresetWindow:
    def __init__(self, page, kind=None):
        self.page, self.app = page, page.app
        a, c = self.app, self.app.c
        from .gui import FlatButton
        old = getattr(page, "preset_window", None)
        if old is not None:
            old.close()
        win = self.win = tk.Toplevel(a.root, bg=c["bg"])
        page.preset_window = self
        win.title("Presets")
        win.transient(a.root)
        self.store = presets.load_store()
        self.kind, self.only_favs, self.shown = kind, False, []
        body = tk.Frame(win, bg=c["card"], padx=16, pady=12)
        body.pack(fill="both", expand=True, padx=10, pady=10)
        a.label(body, "Presets", "h2").pack(anchor="w")
        self.target = a.label(body, "", "small")
        self.target.pack(anchor="w", pady=(2, 8))
        srow = tk.Frame(body, bg=c["card"])
        srow.pack(fill="x")
        a.label(srow, "Search", "small").pack(side="left", padx=(0, 6))
        self.query = tk.StringVar()
        a.entry(srow, self.query, width=28).pack(side="left", ipady=3)
        self.count = a.label(srow, "", "small")
        self.count.pack(side="left", padx=10)
        self.kinds = tk.Frame(body, bg=c["card"])
        self.kinds.pack(fill="x", pady=(8, 2))
        self.tags = tk.Frame(body, bg=c["card"])
        self.tags.pack(fill="x", pady=(2, 6))
        mid = tk.Frame(body, bg=c["card"])
        mid.pack(fill="both", expand=True)
        self.list = tk.Listbox(mid, width=64, height=15, exportselection=False, font=a.f_body, bg=c["entry"], fg=c["text"], selectbackground=c["accent"],
                               selectforeground=c["on_accent"], highlightthickness=0, relief="flat", activestyle="none")
        self.list.pack(side="left", fill="both", expand=True)
        from .gui import FlatScrollbar
        bar = FlatScrollbar(mid, self.list.yview, c)

        def show_bar(lo, hi):                                       # the bar only shows when the list is longer than the window
            if float(lo) <= 0.0 and float(hi) >= 1.0:
                bar.pack_forget()
            else:
                bar.pack(side="left", fill="y")
                bar.set(lo, hi)
        self.list.config(yscrollcommand=show_bar)
        self.detail = a.label(body, "", "small", wraplength=640)
        self.detail.pack(anchor="w", pady=(6, 4))
        row = tk.Frame(body, bg=c["card"])
        row.pack(fill="x", pady=(4, 0))
        FlatButton(row, "Use", self.use, a).pack(side="left")
        FlatButton(row, "Hear it", self.hear, a, kind="secondary").pack(side="left", padx=6)
        FlatButton(row, "Favourite", self.favourite, a, kind="secondary").pack(side="left")
        FlatButton(row, "Delete mine", self.delete, a, kind="secondary").pack(side="left", padx=6)
        FlatButton(row, "Close", self.close, a, kind="secondary").pack(side="right")
        row2 = tk.Frame(body, bg=c["card"])
        row2.pack(fill="x", pady=(6, 0))
        a.label(row2, "Save what you have as your own preset:", "small").pack(side="left", padx=(0, 6))
        for text, kind_ in (("Track setup", "setup"), ("Effect chain", "chain"), ("Master chain", "master")):
            FlatButton(row2, text, lambda k=kind_: self.save_mine(k), a, kind="secondary").pack(side="left", padx=2)
        row3 = tk.Frame(body, bg=c["card"])
        row3.pack(fill="x", pady=(6, 0))
        a.label(row3, "Share or bring in:", "small").pack(side="left", padx=(0, 6))
        FlatButton(row3, "Save mine to a file...", self.export_file, a, kind="secondary").pack(side="left", padx=2)
        FlatButton(row3, "Open a presets file...", self.import_file, a, kind="secondary").pack(side="left", padx=2)
        FlatButton(row3, "Match sound names...", self.match_file, a, kind="secondary").pack(side="left", padx=2)
        FlatButton(row3, "Match effect names...", lambda: self.match_file(("effect", "chain", "master")), a, kind="secondary").pack(side="left", padx=2)
        self.query.trace_add("write", lambda *_: self.fill())
        self.list.bind("<<ListboxSelect>>", lambda e: self.describe())
        self.list.bind("<Double-Button-1>", lambda e: self.use())
        self.tag_filter = None
        win.protocol("WM_DELETE_WINDOW", self.close)
        self.draw_kinds()
        self.fill()

    # ---- the lists ----

    def draw_kinds(self):
        a, c = self.app, self.app.c
        for w in self.kinds.winfo_children():
            w.destroy()
        options = [("All", None, False), ("Favourites", None, True), ("Mine", None, "mine")] + [(label, k, False) for k, label in presets.KINDS.items()]
        for label, kind, fav in options:
            on = (kind == self.kind and not self.only_favs and not fav and label not in ("Favourites", "Mine")) or (bool(fav) and fav == self.only_favs)
            t = tk.Label(self.kinds, text=label, cursor="hand2", font=a.f_small, padx=8, pady=4, bg=c["accent"] if on else c["card2"], fg=c["on_accent"] if on else c["text"])
            t.pack(side="left", padx=(0, 4), pady=2)
            t.bind("<Button-1>", lambda e, k=kind, f=fav: self.pick_kind(k, f))

    def pick_kind(self, kind, fav=False):
        self.kind, self.only_favs, self.tag_filter = kind, fav, None
        self.draw_kinds()
        self.fill()

    def fill(self):
        a, c = self.app, self.app.c
        items = presets.everything(self.store)
        text = self.query.get() + (" " + self.tag_filter if self.tag_filter else "")
        found = presets.search(items, text, self.kind, self.store["favorites"], self.only_favs is True)
        if self.only_favs == "mine":
            found = [p for p in found if p["mine"]]
        self.shown = found[:SHOWN]
        self.list.delete(0, "end")
        favs = set(self.store["favorites"])
        for p in self.shown:
            self.list.insert("end", ("*  " if p["id"] in favs else "    ") + f"{p['name']}    ({presets.KINDS[p['kind']]})" + ("  [mine]" if p["mine"] else ""))
        self.count.config(text=f"{len(found)} presets" + (f" (showing {SHOWN})" if len(found) > SHOWN else ""))
        for w in self.tags.winfo_children():
            w.destroy()
        used = 0
        for tag in presets.all_tags(found):
            used += a.f_small.measure(tag) + 24            # only as many chips as fit, whatever the font is
            if used > 600:
                break
            on = tag == self.tag_filter
            t = tk.Label(self.tags, text=tag, cursor="hand2", font=a.f_small, padx=6, pady=2, bg=c["accent"] if on else c["entry"], fg=c["on_accent"] if on else c["muted"])
            t.pack(side="left", padx=(0, 4))
            t.bind("<Button-1>", lambda e, tg=tag: self.pick_tag(tg))
        tr = self.page.track()
        self.target.config(text=f"Presets will be used on: {tr.name}" if tr else "")
        self.describe()

    def pick_tag(self, tag):
        self.tag_filter = None if tag == self.tag_filter else tag
        self.fill()

    def current(self):
        sel = self.list.curselection()
        return self.shown[sel[0]] if sel and sel[0] < len(self.shown) else None

    def describe(self):
        p = self.current()
        if p is None:
            self.detail.config(text="Pick a preset, then press Use (or double-click). Hear it plays it first without changing your song.")
            return
        extra = {"sound": "Changes the instrument.", "setup": "Changes the instrument, tuning and effects rack.", "chain": "Replaces the track's effects rack.",
                 "master": "Replaces the effects on the whole song.", "effect": "Adds this effect to the track's rack.", "beat": "Fills the drum grid.",
                 "kit": "Changes the drum kit (your pattern stays)."}[p["kind"]]
        self.detail.config(text=f"{p['name']}: {extra}  Tags: {', '.join(t for t in p['tags'] if t != 'mine')}")

    # ---- actions ----

    def use(self):
        p = self.current()
        if p is None:
            return
        page = self.page
        try:
            trial_project = studio.copy_project(page.p)
            presets.apply(p, trial_project, trial_project.tracks[min(self.app.studio_selected, len(trial_project.tracks) - 1)])   # checks first, changes nothing
        except ValueError as e:
            messagebox.showinfo("Presets", f"{e}.", parent=self.win)
            return
        page.edit()
        message = presets.apply(p, page.p, page.track())
        self.app.project_dirty = True
        self.app.set_status(message)
        self.close(refresh=False)
        self.app.show_page("studio")

    def hear(self):
        p = self.current()
        if p is None:
            return
        trial = studio.copy_project(self.page.p)
        t = trial.tracks[min(self.app.studio_selected, len(trial.tracks) - 1)]
        try:
            presets.apply(p, trial, t)
        except ValueError as e:
            self.detail.config(text=f"{e}.")
            return
        if p["kind"] == "sound":
            self.page.hear_phrase(t.sound, t.tune)
        elif p["kind"] == "master":
            self.page.hear_song(trial)
        else:
            self.page.hear_track(t, trial)

    def favourite(self):
        p = self.current()
        if p is None:
            return
        presets.toggle_favorite(self.store, p["id"])
        presets.save_store(self.store)
        sel = self.list.curselection()
        self.fill()
        if sel:
            self.list.selection_set(sel[0])
            self.describe()

    def delete(self):
        p = self.current()
        if p is None or not p["mine"]:
            self.detail.config(text="Only your own presets can be deleted.")
            return
        presets.remove_mine(self.store, p["id"])
        presets.save_store(self.store)
        self.fill()

    def save_mine(self, kind):
        track = self.page.track()
        name = simpledialog.askstring("Save preset", "Name for this preset:", parent=self.win)
        if not name or not name.strip():
            return
        try:
            presets.add_mine(self.store, kind, name, track, self.page.p)
        except ValueError as e:
            messagebox.showinfo("Presets", f"{e}.", parent=self.win)
            return
        presets.save_store(self.store)
        self.fill()
        self.detail.config(text=f"Saved \"{name.strip()}\" to your presets (press Mine above the list to see all your own).")

    def export_file(self):
        from tkinter import filedialog
        if not self.store["mine"]:
            self.detail.config(text="You have no presets of your own yet. Save a track setup, effect chain or master chain first.")
            return
        path = filedialog.asksaveasfilename(parent=self.win, defaultextension=".json", filetypes=[("FirstNote presets", "*.json")], initialfile="my presets.json")
        if path:
            n = presets.export_mine(self.store, path)
            self.detail.config(text=f"Saved {n} preset{'s' if n != 1 else ''} to {path.split('/')[-1].split(chr(92))[-1]}.")

    def import_file(self):
        from tkinter import filedialog
        path = filedialog.askopenfilename(parent=self.win, filetypes=[("FirstNote presets", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            added, skipped = presets.import_mine(self.store, path)
        except ValueError as e:
            self.detail.config(text=f"{e}.")
            return
        presets.save_store(self.store)
        self.fill()
        self.detail.config(text=f"Added {added} preset{'s' if added != 1 else ''} to your own" + (f" ({skipped} could not be used)." if skipped else "."))

    def match_file(self, kinds=("sound", "setup")):
        from tkinter import filedialog
        path = filedialog.askopenfilename(parent=self.win, title="Choose a text file with one " + ("sound" if "sound" in kinds else "effect") + " name on each line", filetypes=[("Text", "*.txt"), ("All files", "*.*")])
        if not path:
            return
        try:
            names = presets.read_name_list(path)
        except ValueError as e:
            self.detail.config(text=f"{e}.")
            return
        self.show_matches(presets.match_names(names, presets.everything(self.store), kinds))

    def show_matches(self, results):
        """A window listing each name and the nearest FirstNote sound, with how sure the match is."""
        a, c = self.app, self.app.c
        from .gui import FlatButton
        win = self.match_win = tk.Toplevel(a.root, bg=c["bg"])
        win.title("Nearest sounds")
        win.transient(a.root)
        body = tk.Frame(win, bg=c["card"], padx=16, pady=12)
        body.pack(fill="both", expand=True, padx=10, pady=10)
        a.label(body, "Nearest FirstNote sounds", "h2").pack(anchor="w")
        a.label(body, "A guide only: it compares the words in each name, so listen before you trust it.", "small").pack(anchor="w", pady=(2, 8))
        box = tk.Text(body, width=70, height=16, font=a.f_body, bg=c["entry"], fg=c["text"], relief="flat", highlightthickness=0, wrap="none")
        box.pack(fill="both", expand=True)
        lines = [f"{name}  ->  " + (f"{p['name']}  ({q})" if p else "no close match") for name, p, q in results]
        box.insert("1.0", "\n".join(lines) or "The file had no names in it.")
        box.config(state="disabled")
        FlatButton(body, "Close", win.destroy, a, kind="secondary").pack(anchor="e", pady=(10, 0))

    def close(self, refresh=False):
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if getattr(self.page, "preset_window", None) is self:
            self.page.preset_window = None
