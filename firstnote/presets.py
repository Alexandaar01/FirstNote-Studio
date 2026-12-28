"""The Preset menu: one list of every preset FirstNote Studio has, with search, tags, favourites and your own presets.

A preset is a small dict:  {"id", "kind", "name", "tags", "data", "mine"}.  Kinds:
  sound   an instrument preset (a track's sound)
  setup   a whole track: sound + tuning + effects rack
  chain   an effects rack for a track
  master  an effects rack for the whole song
  effect  one effect with its knobs (added to the track's rack)
  beat    a drum pattern
  kit     a drum kit
Everything factory-made here is original. Your own presets and favourites are kept in presets.json in the data folder.
"""

import functools
import json
import os

from . import drums, effects, instruments, presets_data, rack, studio

KINDS = {"sound": "Sounds", "setup": "Track setups", "chain": "Effect chains", "master": "Master chains",
         "effect": "Single effects", "beat": "Beats", "kit": "Drum kits"}
MAX_USER = 400


def _words(text):
    return [w for w in "".join(ch.lower() if ch.isalnum() else " " for ch in text).split() if w]


@functools.lru_cache(maxsize=1)
def factory():
    """Every preset that comes with the app (about 600)."""
    out = []
    for key, v in instruments.INSTRUMENTS.items():
        for pname in v["presets"]:
            sound = key if pname == "Default" else f"{key}/{pname}"
            label = v["name"] if pname == "Default" else f"{v['name']} - {pname}"
            out.append(dict(id=f"sound:{sound}", kind="sound", name=label, tags=[v["cat"].lower()] + _words(v["name"]) + _words(pname if pname != "Default" else ""),
                            data={"sound": sound}, mine=False))
    for name, (tags, chain) in presets_data.CHAINS.items():
        out.append(dict(id=f"chain:{name}", kind="chain", name=name, tags=tags, data={"rack": chain}, mine=False))
    for name, (tags, sound, tune, chain) in presets_data.SETUPS.items():
        out.append(dict(id=f"setup:{name}", kind="setup", name=name, tags=tags, data={"sound": sound, "tune": tune, "rack": presets_data.CHAINS[chain][1]}, mine=False))
    for name, (tags, chain) in presets_data.MASTER.items():
        out.append(dict(id=f"master:{name}", kind="master", name=name, tags=tags, data={"rack": chain}, mine=False))
    for etype, e in rack.EFFECTS.items():
        for pname in e["presets"]:
            if pname == "Default":
                continue
            out.append(dict(id=f"effect:{etype}/{pname}", kind="effect", name=f"{e['name']} - {pname}", tags=[e["group"].lower(), etype] + _words(pname),
                            data={"effect": rack.new_effect(etype, pname)}, mine=False))
    for name in studio.DRUM_PRESETS:
        out.append(dict(id=f"beat:{name}", kind="beat", name=name, tags=["drums", "beat", "pattern"] + _words(name), data={"beat": name}, mine=False))
    for kit in drums.KIT_NAMES:
        out.append(dict(id=f"kit:{kit}", kind="kit", name=f"{kit} kit", tags=["drums", "kit"] + _words(kit), data={"kit": kit}, mine=False))
    return out


# ---------------------------------------------------------------- your presets and favourites

def store_path():
    from .library import data_dir
    return os.path.join(data_dir(), "presets.json")


def load_store(path=None):
    """{"favorites": [ids], "mine": [presets]}. A missing or damaged file gives an empty store."""
    try:
        with open(path or store_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    favs = [str(x) for x in data.get("favorites", []) if isinstance(x, str)] if isinstance(data, dict) else []
    mine = []
    for p in (data.get("mine", []) if isinstance(data, dict) else [])[:MAX_USER]:
        item = _clean_user(p)
        if item:
            mine.append(item)
    return {"favorites": favs, "mine": mine}


def _clean_user(p):
    if not isinstance(p, dict) or p.get("kind") not in ("setup", "chain", "master", "sound") or not str(p.get("name", "")).strip():
        return None
    d = p.get("data") if isinstance(p.get("data"), dict) else {}
    data = {}
    if "sound" in d and instruments.valid(d["sound"]):
        data["sound"] = d["sound"]
    if "tune" in d and p["kind"] == "setup":
        data["tune"] = effects.clean_tune(d["tune"])
    if "rack" in d:
        data["rack"] = rack.clean_rack(d["rack"])
    name = str(p["name"]).strip()[:40]
    tags = [str(t)[:20] for t in p.get("tags", []) if isinstance(t, str)][:8] if isinstance(p.get("tags"), list) else []
    return dict(id=f"mine:{p['kind']}:{name}", kind=p["kind"], name=name, tags=tags + ["mine"], data=data, mine=True)


def save_store(store, path=None):
    path = path or store_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    doc = {"favorites": store["favorites"], "mine": [{"kind": p["kind"], "name": p["name"], "tags": [t for t in p["tags"] if t != "mine"], "data": p["data"]} for p in store["mine"]]}
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
    os.replace(path + ".tmp", path)


def everything(store=None):
    store = store if store is not None else load_store()
    return store["mine"] + factory()


def toggle_favorite(store, preset_id):
    if preset_id in store["favorites"]:
        store["favorites"].remove(preset_id)
    else:
        store["favorites"].append(preset_id)
    return preset_id in store["favorites"]


def add_mine(store, kind, name, track=None, project=None):
    """Save the current track (or the song's master rack) as your own preset. Same name and kind replaces the old one."""
    if kind == "master":
        data = {"rack": rack.clean_rack(project.master)}
    elif kind == "chain":
        data = {"rack": rack.clean_rack(track.rack)}
    elif kind == "sound":
        data = {"sound": track.sound}
    elif kind == "setup":
        data = {"sound": track.sound, "tune": effects.clean_tune(track.tune), "rack": rack.clean_rack(track.rack)}
    else:
        raise ValueError("can't save that kind of preset")
    item = _clean_user(dict(kind=kind, name=name, tags=[], data=data))
    if item is None:
        raise ValueError("give the preset a name")
    store["mine"] = [p for p in store["mine"] if p["id"] != item["id"]] + [item]
    del store["mine"][:-MAX_USER]
    return item


def remove_mine(store, preset_id):
    store["mine"] = [p for p in store["mine"] if p["id"] != preset_id]
    if preset_id in store["favorites"]:
        store["favorites"].remove(preset_id)


# ---------------------------------------------------------------- sharing your presets, and matching sound names
FILE_FORMAT = "firstnote-presets"
MAX_FILE = 1_000_000          # a presets file bigger than this is not read


def export_mine(store, path, ids=None):
    """Save your own presets (all of them, or just the ones whose ids are given) to a file you can keep or give to a friend. Returns how many were saved."""
    chosen = [p for p in store["mine"] if ids is None or p["id"] in ids]
    doc = {"format": FILE_FORMAT, "version": 1,
           "presets": [{"kind": p["kind"], "name": p["name"], "tags": [t for t in p["tags"] if t != "mine"], "data": p["data"]} for p in chosen]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
    return len(chosen)


def import_mine(store, path):
    """Read a presets file made by export_mine into your own presets (a preset with the same name and kind is replaced). Returns (added, skipped);
    raises ValueError with a plain sentence when the file is not a FirstNote presets file."""
    try:
        if os.path.getsize(path) > MAX_FILE:
            raise ValueError("That file is too big to be a presets file")
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("That file could not be read as a FirstNote presets file") from None
    if not isinstance(doc, dict) or doc.get("format") != FILE_FORMAT or not isinstance(doc.get("presets"), list):
        raise ValueError("That is not a FirstNote presets file")
    added = skipped = 0
    for raw in doc["presets"][:MAX_USER]:
        item = _clean_user(raw)
        if item is None:
            skipped += 1
            continue
        store["mine"] = [p for p in store["mine"] if p["id"] != item["id"]] + [item]
        added += 1
    del store["mine"][:-MAX_USER]
    return added, skipped


SOUND_WORDS = {"ep": "electric piano", "rhodes": "electric piano", "wurli": "electric piano", "grand": "piano", "organ": "organ", "pad": "pad", "lead": "lead",
               "strings": "strings", "str": "strings", "brass": "brass", "bass": "bass", "pluck": "pluck", "vox": "voice", "vocal": "voice", "choir": "choir",
               "sax": "sax", "gtr": "guitar", "guitar": "guitar", "kit": "kit", "arp": "arp", "bell": "bell", "bells": "bell", "flute": "flute", "synth": "synth",
               "comp": "compressor", "compression": "compressor", "verb": "reverb", "room": "reverb", "hall": "reverb", "plate": "reverb", "delay": "echo",
               "eq": "equalizer", "parametric": "equalizer", "deess": "deesser", "chor": "chorus", "dist": "distortion", "overdrive": "distortion",
               "saturator": "distortion", "limiter": "limiter", "maximizer": "limiter", "gate": "gate", "denoiser": "denoise"}


def read_name_list(path):
    """The lines of a plain text file (one sound name per line, at most 500 lines), for match_names."""
    try:
        if os.path.getsize(path) > MAX_FILE:
            raise ValueError("That file is too big to be a list of names")
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = [ln.strip() for ln in f.read().splitlines()]
    except OSError:
        raise ValueError("That file could not be read") from None
    return [ln[:80] for ln in lines if ln][:500]


def match_names(names, items=None, kinds=("sound", "setup")):
    """For each name (for instance from a list of the sounds or effects in another program), the nearest FirstNote sound or track setup
    (or, with kinds=("effect", "chain", "master"), the nearest single effect or effect chain).
    Returns [(name, preset or None, "exact" | "close" | "rough" | "none")]. It compares words only, so treat it as a starting point."""
    items = [p for p in (items if items is not None else everything()) if p["kind"] in kinds]
    prepared = [(p, set(_words(p["name"])), set(p["tags"]), " ".join(_words(p["name"]))) for p in items]
    out = []
    for name in names:
        words = _words(name)
        full = " ".join(words)
        want = set(words)
        for w in words:
            if w in SOUND_WORDS:
                want |= set(_words(SOUND_WORDS[w]))
        if not want:
            out.append((name, None, "none"))
            continue
        best, best_score = None, 0.0
        for p, in_name, in_tags, plain in prepared:
            if plain == full:
                best, best_score = p, 2.0
                break
            score = (len(want & in_name) + 0.6 * len(want & in_tags - in_name)) / len(want) - 0.01 * max(0, len(plain.split()) - len(want)) + (0.02 if p["kind"] == "sound" else 0)
            if score > best_score:
                best, best_score = p, score
        quality = "exact" if best_score >= 2.0 else "close" if best_score >= 0.6 else "rough" if best_score >= 0.3 else "none"
        out.append((name, best if quality != "none" else None, quality))
    return out


# ---------------------------------------------------------------- finding and using presets

def search(items, text="", kind=None, favorites=None, only_favorites=False):
    """Presets whose name, tags or kind contain every word typed. Favourites float to the top."""
    words = _words(text)
    favs = set(favorites or [])
    found = []
    for p in items:
        if kind and p["kind"] != kind:
            continue
        if only_favorites and p["id"] not in favs:
            continue
        hay = " ".join([p["name"].lower(), " ".join(p["tags"]), KINDS[p["kind"]].lower()])
        if all(w in hay for w in words):
            found.append(p)
    return sorted(found, key=lambda p: (p["id"] not in favs,))


def all_tags(items):
    seen = {}
    for p in items:
        for t in p["tags"]:
            seen[t] = seen.get(t, 0) + 1
    return [t for t, _n in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))]


def apply(preset, project, track):
    """Put a preset onto a track (or the song). Returns a short plain sentence that says what changed."""
    kind, d = preset["kind"], preset["data"]
    if kind == "master":
        project.master = rack.clean_rack(d.get("rack"))
        return f"Master effects: {preset['name']}."
    if track is None:
        raise ValueError("pick a track first")
    if kind == "sound":
        if track.kind != "melody":
            raise ValueError("sounds go on melody tracks")
        track.sound = d["sound"] if instruments.valid(d.get("sound")) else track.sound
        return f"{track.name} now plays {instruments.label(track.sound)}."
    if kind == "setup":
        if track.kind != "melody":
            raise ValueError("track setups go on melody tracks")
        if instruments.valid(d.get("sound")):
            track.sound = d["sound"]
        track.tune = effects.clean_tune(d.get("tune", {})) if d.get("tune") else {}
        track.rack = rack.clean_rack(d.get("rack"))
        return f"{track.name} is set up as \"{preset['name']}\"."
    if kind == "chain":
        track.rack = studio.copy_rack(rack.clean_rack(d.get("rack")))
        return f"{track.name} effects: {preset['name']}."
    if kind == "effect":
        e = rack.clean_effect(d.get("effect"))
        if e is None:
            raise ValueError("that effect isn't available")
        if len(track.rack) >= rack.MAX_SLOTS:
            raise ValueError(f"a rack holds up to {rack.MAX_SLOTS} effects")
        track.rack = rack.clean_rack(track.rack) + [e]
        return f"Added {rack.EFFECTS[e['type']]['name']} to {track.name}."
    if kind == "beat":
        if track.kind != "drums":
            raise ValueError("beats go on the drums track")
        studio.apply_drum_preset(track, d["beat"], project.steps)
        return f"Beat: {preset['name']}."
    if kind == "kit":
        if track.kind != "drums":
            raise ValueError("kits go on the drums track")
        track.kit = d["kit"] if d.get("kit") in drums.KITS else track.kit
        return f"{track.name} uses the {track.kit} kit."
    raise ValueError("unknown preset")
