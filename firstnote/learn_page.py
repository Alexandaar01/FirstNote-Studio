"""The Learn page: ear-training questions (intervals, chords, higher or lower). Everything is made and played on this computer."""

import random
import time
import tkinter as tk

from . import learn, settings


class LearnView:
    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.rng = random.Random()
        self.kind = tk.StringVar(value=app.prefs.get("learn_kind", "interval"))
        self.level = tk.StringVar(value=str(app.prefs.get("learn_level", 1)))
        self.q = None
        self.answered = False
        self.build()
        self.next_question(play=False)

    def build(self):
        a, c = self.app, self.app.c
        from .gui import FlatButton
        top = a.card(self.parent)
        head = tk.Frame(top, bg=c["card"])
        head.pack(fill="x")
        a.label(head, "Pick a drill", "h2").pack(side="left")
        a.label(head, "Short ear-training questions. Nothing is recorded and nothing leaves your computer.", "small").pack(side="left", padx=14)
        row = tk.Frame(top, bg=c["card"])
        row.pack(fill="x", pady=(12, 0))
        a.caption(row, "Exercise").pack(side="left", padx=(0, 8))
        a.segment(row, list(learn.EXERCISES.items()), self.kind, self.changed).pack(side="left")
        row2 = tk.Frame(top, bg=c["card"])                       # the level has its own row, so neither choice is ever cut off in a narrow window
        row2.pack(fill="x", pady=(8, 0))
        a.caption(row2, "Level").pack(side="left", padx=(0, 8))
        a.segment(row2, [(str(k), v) for k, v in learn.LEVEL_NAMES.items()], self.level, self.changed).pack(side="left")

        desk = a.card(self.parent)
        self.prompt = a.label(desk, "", "body", wraplength=640)
        self.prompt.pack(anchor="w")
        bar = tk.Frame(desk, bg=c["card"])
        bar.pack(fill="x", pady=(12, 8))
        self.play_btn = FlatButton(bar, "Play", self.play, a, glyph="play")
        self.play_btn.pack(side="left")
        self.next_btn = FlatButton(bar, "Next question", lambda: self.next_question(), a, kind="secondary")
        self.next_btn.pack(side="left", padx=8)
        FlatButton(bar, "Cheat sheet", self.show_cheat_sheet, a, kind="ghost").pack(side="left")
        self.choices = tk.Frame(desk, bg=c["card"])
        self.choices.pack(fill="x", pady=(4, 0))
        self.feedback = tk.Label(desk, text="", font=a.f_button, bg=c["card"], fg=c["text"], anchor="w", justify="left", wraplength=640)
        self.feedback.pack(fill="x", pady=(12, 0))

        self.score_card = a.card(self.parent)
        srow = tk.Frame(self.score_card, bg=c["card"])
        srow.pack(fill="x")
        self.ring = tk.Canvas(srow, width=130, height=88, bg=c["card"], highlightthickness=0, bd=0)
        self.ring.pack(side="right", padx=(8, 0))
        stext = tk.Frame(srow, bg=c["card"])
        stext.pack(side="left", fill="x", expand=True)
        self.score_label = a.label(stext, "", "body", wraplength=480)
        self.score_label.pack(anchor="w")
        self.days_label = a.label(stext, "", "small", wraplength=480)
        self.days_label.pack(anchor="w", pady=(4, 0))
        self.advice = a.label(stext, "", "small", wraplength=480)
        self.advice.pack(anchor="w", pady=(4, 0))
        a.label(self.score_card, "Tips: for intervals, think of a song you know that starts with that jump. For chords, major sounds bright and "
                                 "minor sounds sad; diminished is tense and augmented is dreamy.", "small", wraplength=640).pack(anchor="w", pady=(8, 0))

    def level_number(self):
        return int(self.level.get())

    def changed(self, *_):
        self.app.prefs["learn_kind"], self.app.prefs["learn_level"] = self.kind.get(), self.level_number()
        settings.save(self.app.prefs)
        self.next_question(play=False)

    def next_question(self, play=True):
        self.q = learn.question(self.kind.get(), self.level_number(), self.rng)
        self.answered = False
        self.prompt.config(text=self.q["prompt"])
        self.feedback.config(text="")
        for w in self.choices.winfo_children():
            w.destroy()
        from .gui import FlatButton
        per_row = 4
        row = None
        for i, name in enumerate(self.q["choices"]):
            if i % per_row == 0:
                row = tk.Frame(self.choices, bg=self.app.c["card"])
                row.pack(anchor="w", pady=(0, 6))
            FlatButton(row, name, lambda n=name: self.answer(n), self.app, kind="secondary").pack(side="left", padx=(0, 6))
        self.show_score()
        if play:
            self.play()

    def show_cheat_sheet(self):
        """What each answer sounds like (it never says which one is right), in the feedback line."""
        self.feedback.config(text="\n".join(learn.cheat_sheet(self.kind.get(), self.level_number())), fg=self.app.c["muted"])

    def play(self):
        from .notation import play_samples
        if self.q:
            play_samples(learn.render(self.q), "firstnote_ear.wav")

    def answer(self, name):
        if self.answered or not self.q:
            return
        self.answered = True
        right = name == self.q["answer"]
        learn.record_answer(self.app.prefs, self.kind.get(), self.level_number(), right)
        learn.record_day(self.app.prefs, time.time() // 86400)
        settings.save(self.app.prefs)
        c = self.app.c
        if right:
            self.feedback.config(text=f"Yes, it was {self.q['answer']}.", fg=c["good"])
        else:
            self.feedback.config(text=f"Not this time. You chose {name}; it was {self.q['answer']}. Press Play to hear it again.", fg=c["bad"])
        self.show_score()

    def draw_ring(self, s):
        """The score as a half-circle meter: the more answers right, the further round it lights (green is good here, so the bands run the other way)."""
        from .gui import draw_gauge
        c = self.app.c
        self.ring.delete("all")
        share = s["right"] / s["asked"] if s["asked"] else 0.0
        mirrored = dict(c, good=c["bad"], bad=c["good"])          # for a score, high is good, so red is on the left and green on the right
        draw_gauge(self.ring, 65, 62, 52, share, mirrored)
        self.ring.create_text(65, 78, text=f"{share * 100:.0f}% right" if s["asked"] else "no answers yet", fill=c["muted"], font=self.app.f_caption)

    def show_score(self):
        s = learn.get_score(self.app.prefs, self.kind.get(), self.level_number())
        if s["asked"]:
            self.score_label.config(text=f"{learn.EXERCISES[self.kind.get()]}, {learn.LEVEL_NAMES[self.level_number()]}: "
                                         f"{s['right']} of {s['asked']} right ({s['right'] / s['asked']:.0%}). Streak {s['streak']}, best streak {s['best']}.")
        else:
            self.score_label.config(text="No answers yet at this level. Press Play, then pick an answer.")
        self.draw_ring(s)
        days = learn.day_streak(self.app.prefs, time.time() // 86400)
        self.days_label.config(text=(f"You have practised {days} day{'s' if days != 1 else ''} in a row." if days else "Answer a question today to start a daily streak."))
        step = learn.suggest_level(s)
        lvl = self.level_number()
        msg = ""
        if step > 0 and lvl < 3:
            msg = "You are doing very well here. Try the next level."
        elif step < 0 and lvl > 1:
            msg = "This one is hard right now. The easier level is a good way to build up."
        self.advice.config(text=msg)
