"""Chooses which picture to show. Falls back to the train from the presentation."""
import glob
import json
import os

from data import TRAINS

ROOT = os.path.dirname(os.path.abspath(__file__))
FALLBACK = "img/slide_train.jpg"


def _credits():
    try:
        with open(os.path.join(ROOT, "static", "photos", "credits.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def picture(name, number=0):
    """name is a train template or gallery key; number picks one of its photos."""
    files = sorted(glob.glob(os.path.join(ROOT, "static", "photos", f"{name}_*.jpg")))
    if not files:
        return {"src": FALLBACK, "real": False, "credit": None}
    filename = os.path.basename(files[number % len(files)])
    return {"src": "photos/" + filename, "real": True, "credit": _credits().get(filename)}


def train_picture(train):
    same_type = [no for no, t in TRAINS.items() if t["tpl"] == train["tpl"]]
    return picture(train["tpl"], same_type.index(train["no"]))


def all_credits():
    return [c for name, c in sorted(_credits().items())
            if os.path.exists(os.path.join(ROOT, "static", "photos", name))]
