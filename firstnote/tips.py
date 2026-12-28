"""Short tips shown on the Check page, one at a time. They are written by hand and need no internet."""

TIPS = [
    "Press Ctrl+B (Cmd+B on a Mac) to shrink the side rail to icons and give every page more room.",
    "Right-click almost anything in the Studio (a track, a note, an empty bar) for a menu of what you can do there.",
    "The Mix report in the Mixer shows the sound's shape and explains it in plain words.",
    "Rest your pointer on a slim-rail icon for half a second and its name appears.",
    "Click the bar at the bottom of the window to read the last messages again.",
    "Ctrl+plus and Ctrl+minus make the writing bigger or smaller everywhere.",
    "Your licence key is saved on this computer, so you only type it once, even after an update.",
    "In the Studio, Shift+drag draws a box to pick several notes at once.",
    "Mix A/B in the Mixer remembers two versions of your mix so you can flip between them.",
    "Save your own effect chains as presets, then share them with a friend as a small file.",
    "Make room in the Mix report puts gentle cuts on crowded tracks so the strongest one stays clear.",
    "Check this recording tells you in plain words if a take is too loud, too quiet or noisy.",
    "Soften the crackle can repair a recording that was too loud when it was made.",
    "Press Tab to move from button to button and Enter or Space to press one, no mouse needed.",
    "Surprise me with a look (Settings > Comfort) picks a look at random if you cannot decide.",
    "A melody that matches a famous tune by chance is normal: look at how many notes in a row match, not just the percentage.",
    "Write notes can use every Studio sound, and Save to Studio sends your piece straight to the piano roll.",
    "Learn has short ear-training drills; ten minutes a day beats an hour once a week.",
    "Nothing records unless you click Record, and a red banner shows the whole time the microphone is open.",
    "Your music never leaves your computer. The internet is only used when you click something that says so.",
]


def tip_for(day_number, step=0):
    """The tip for a day (a whole number such as days since 1970), moved on by `step` when the person asks for the next one."""
    return TIPS[(int(day_number) + int(step)) % len(TIPS)]
